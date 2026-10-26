"""Development/tuning runner for choke-point prediction (train + development only).

The sealed test evaluator is a separate phase and refuses to run without a frozen configuration. Labels are read
only from the development label file and never written into prediction artifacts. Primary Q-learning evaluation is
greedy (epsilon 0) on a frozen Q-table; exploratory rollouts are a separate, excluded diagnostic.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import inspect
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.agents.qlearning import QLearningAgent  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_evaluator as ev  # noqa: E402
from rladpath.evaluation import choke_point_predictor as pr  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.rewards import reward_contract  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402

PROTOCOL_RUN = ROOT / 'outputs/choke_point_protocol_v2/20261023T181102Z'
REQUALIFICATION = ROOT / 'outputs/choke_point_protocol_v2_requalification/20261024T011554Z'
AMENDMENT = ROOT / 'configs/evaluation/choke_point_metric_amendment_v1_1.yaml'
CONTRACT = ROOT / 'configs/evaluation/choke_point_ground_truth_contract.yaml'
SOURCE_FILES = ('src/rladpath/evaluation/choke_point_predictor.py', 'src/rladpath/evaluation/choke_point_evaluator.py',
                'src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/agents/qlearning.py',
                'src/rladpath/rewards.py', 'src/rladpath/actions/action_model.py',
                'src/rladpath/env/attack_path_env.py', 'src/rladpath/planning.py', 'scripts/run_choke_point_predictor.py')
MAIN_METHODS = ('q_learning', 'bfs', 'dijkstra')
VARIANTS = ('bfs_k3', 'dijkstra_k3')
DIJKSTRA_RATIONALE = ('type-weighted-v1 is a modeled static cost, not a measurement: session-credential and roasting '
                      'actions are weighted above direct control and access actions because they need an existing '
                      'session or a cracking step. The project has no measured risk (unit-action-v1 is its only canonical '
                      'cost, and it makes Dijkstra equal BFS). Sensitivity is run on train/development only.')
SENSITIVITY = {
    'unit-action-v1': {'version': 'unit-action-v1', 'units': 'modeled action', 'by_type': {}},
    'type-weighted-v1': pr.DIJKSTRA_COSTS,
    'type-weighted-session3': {**pr.DIJKSTRA_COSTS, 'version': 'type-weighted-session3',
                               'by_type': {**pr.DIJKSTRA_COSTS['by_type'], 'SESSION_CREDENTIAL_ACCESS': 3}},
    'type-weighted-session05': {**pr.DIJKSTRA_COSTS, 'version': 'type-weighted-session05',
                                'by_type': {**pr.DIJKSTRA_COSTS['by_type'], 'SESSION_CREDENTIAL_ACCESS': 0.5}}}
DEFAULT_CONFIG = {
    'top_k': pr.TOP_K, 'weights': dict(pr.DEFAULT_WEIGHTS),
    'q_learning': {'episodes': 300, 'alpha': 0.2, 'gamma': 0.9, 'epsilon_start': 1.0, 'epsilon_min': 0.05,
                   'epsilon_decay': 0.985, 'exploration_strategy': 'type_balanced', 'reverse_episode_replay': True,
                   'seeds': [11, 12, 13, 14, 15], 'evaluation_epsilon': 0.0, 'evaluation_seeds': [101, 102, 103],
                   'rollouts_per_evaluation_seed': 20, 'diagnostic_exploratory_epsilon': 0.1},
    'planners': {'k_paths': 3, 'max_states': 5000, 'max_seconds': 30, 'dijkstra_costs': pr.DIJKSTRA_COSTS,
                 'dijkstra_rationale': DIJKSTRA_RATIONALE, 'dijkstra_cost_is_modeled_assumption': True},
    'action_context': 'dependency_slice (target-derived, label-free), shared by all methods',
    'dependency_slice_sha256': hashlib.sha256(inspect.getsource(gt.dependency_slice).encode()).hexdigest(),
    'no_evidence_padding': True, 'tuning_splits': ['train', 'development']}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tasks_of(protocol, splits):
    return [(split, t) for split in splits for t in protocol[split + '_tasks']]


def build_env(models, task, manifest):
    if task['dataset_id'] not in models:
        models[task['dataset_id']] = load_model(ROOT / 'configs/datasets' / f"{task['dataset_id']}.yaml")
    config, graph, actions = models[task['dataset_id']]
    context = next(c for c in [*manifest['datasets']['train_development'], manifest['datasets']['test']]
                   if c['dataset_id'] == task['dataset_id'])
    if gt.graph_fingerprint(graph) != context['graph_fingerprint'] or \
            gt.catalog_fingerprint(actions) != context['action_catalog_fingerprint']:
        raise ValueError(f"task context fingerprint mismatch for {task['dataset_id']}")
    env = AttackPathEnv(graph, actions, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                        action_model_version=config['action_model_version'])
    return pr.task_env(env), len(actions), config


def train_agent(env, seed, settings):
    started = perf_counter()
    agent = QLearningAgent(env, settings['alpha'], settings['gamma'], settings['epsilon_start'],
                           settings['epsilon_min'], settings['epsilon_decay'], seed=seed,
                           exploration_strategy=settings['exploration_strategy'],
                           reverse_episode_replay=settings['reverse_episode_replay'])
    history = agent.train(settings['episodes'])
    return agent, {'training_seed': seed, 'episodes': settings['episodes'],
                   'training_seconds': round(perf_counter() - started, 2),
                   'training_successes': sum(1 for h in history if h['success']),
                   **agent.training_update_metadata()}


def predict_task(env, task, config, with_sensitivity):
    q, planners = config['q_learning'], config['planners']
    main, diagnostics, sensitivity = [], [], []
    for algorithm in ('bfs', 'dijkstra'):
        main.append(pr.planner_prediction(env, task['task_id'], algorithm, config['weights'],
                                          planners['max_states'], planners['max_seconds']))
        diagnostics.append(pr.planner_k_diverse_prediction(env, task['task_id'], algorithm, planners['k_paths'],
                                                           config['weights'], planners['max_states'],
                                                           planners['max_seconds']))
    if with_sensitivity:
        for name, costs in SENSITIVITY.items():
            p = pr.planner_prediction(env, task['task_id'], 'dijkstra', config['weights'], planners['max_states'],
                                      planners['max_seconds'], cost_config=costs)
            sensitivity.append({**p, 'method': 'dijkstra', 'cost_variant': name})
    for seed in q['seeds']:
        agent, training = train_agent(env, seed, q)
        common = dict(rollouts=q['rollouts_per_evaluation_seed'], weights=config['weights'], training=training,
                      eval_seeds=q['evaluation_seeds'])
        main.append(pr.q_learning_prediction(env, task['task_id'], agent, seed, epsilon=q['evaluation_epsilon'],
                                             mode='primary_greedy', **common))
        diagnostics.append(pr.q_learning_prediction(env, task['task_id'], agent, seed,
                                                    epsilon=q['diagnostic_exploratory_epsilon'],
                                                    mode='exploratory_evidence', **common))
    return main, diagnostics, sensitivity


def cluster_of(task):
    s = task['structure']
    return f"paths{s['minimal_path_count']}-fam{s['internal_route_family_count']}-cand{s['internal_candidate_count']}"


def metric_rows(predictions, labels, task_index):
    rows = []
    for p in predictions:
        split, task = task_index[p['task_id']]
        positives = labels.positives(p['task_id'], split)
        keys = p['extended_ranking_keys']
        metrics = ev.task_metrics(keys, positives) or {}
        # Top-K metrics use the returned list only; the denominator stays K.
        top = ev.task_metrics(keys[:p['top_k']], positives) or {}
        metrics.update({f: top[f] for f in ev.METRIC_FIELDS if f in top})
        metrics['first_positive_rank'] = ev.task_metrics(keys, positives)['first_positive_rank'] if positives else None
        rows.append({'method': p['method'], 'task_id': p['task_id'], 'split': split, 'seed': p['seed'],
                     'cluster': cluster_of(task), 'evidence_scope': p['evidence_scope'],
                     'replay_validity': p['replay_validity'], 'returned_candidate_count': p['returned_candidate_count'],
                     'candidate_shortfall_reason': p['candidate_shortfall_reason'], 'positive_count': len(positives),
                     'ranked_candidates': len(keys), **metrics})
    return rows


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def task_level(rows):
    """One row per (method, task); training seeds are averaged, deterministic baselines count once."""
    grouped = {}
    for r in rows:
        grouped.setdefault((r['method'], r['task_id']), []).append(r)
    out = []
    for (method, task_id), items in sorted(grouped.items()):
        row = {k: items[0][k] for k in ('method', 'task_id', 'split', 'cluster', 'positive_count')}
        row.update(aggregation_level='task_mean_over_training_seeds' if len(items) > 1 else 'single_deterministic_run',
                   samples=len(items))
        for f in (*ev.METRIC_FIELDS, 'replay_validity', 'returned_candidate_count'):
            row[f] = mean_or_none(i.get(f) for i in items)
        ranks = sorted(i['first_positive_rank'] for i in items if i.get('first_positive_rank') is not None)
        row['first_positive_rank'] = ranks[len(ranks) // 2] if ranks else None
        row['ranked_candidates'] = max(i['ranked_candidates'] for i in items)
        out.append(row)
    return out


def write_csv(path, rows):
    fields = sorted({k for r in rows for k in r})
    with Path(path).open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def comparison(task_rows, methods, key, level, group_name):
    out = []
    for method in methods:
        subset = [r for r in task_rows if r['method'] == method]
        for group, value in ev.aggregate(subset, key=key).items():
            out.append({'method': method, 'aggregation_level': level, group_name: group,
                        'task_count': value['tasks'], 'sample_count': sum(r['samples'] for r in subset
                                                                          if key(r) == group), **value})
    return out


def run(args):
    protocol = json.loads((PROTOCOL_RUN / 'protocol.json').read_text(encoding='utf-8-sig'))
    manifest = json.loads((PROTOCOL_RUN / 'discovery_manifest.json').read_text(encoding='utf-8-sig'))
    labels = ev.DevelopmentLabels(PROTOCOL_RUN / 'ground_truth_train_dev.json')
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if args.seeds:
        config['q_learning']['seeds'] = args.seeds
    if args.episodes:
        config['q_learning']['episodes'] = args.episodes
    if args.weights:
        config['weights'] = dict(zip(('coverage', 'visit_frequency', 'path_centrality'), args.weights))
    tasks = tasks_of(protocol, config['tuning_splits'])
    if args.task_index is not None:
        tasks = [tasks[args.task_index]]
    index = {t['task_id']: (s, t) for s, t in tasks}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / 'outputs/choke_point_predictor' / run_id
    out.mkdir(parents=True)
    models, main, diag, sens, slices, timing = {}, [], [], [], {}, {}
    first_env = None
    for split, task in tasks:
        env, catalog_size, _ = build_env(models, task, manifest)
        first_env = first_env or env
        started = perf_counter()
        m, d, s = predict_task(env, task, config, with_sensitivity=not args.no_sensitivity)
        main += m
        diag += d
        sens += s
        timing[task['task_id']] = round(perf_counter() - started, 2)
        slices[task['task_id']] = {'slice_action_count': len(env.actions_dict), 'catalog_action_count': catalog_size}
        print(task['task_id'], timing[task['task_id']], 's', flush=True)

    def dump(name, items):
        with (out / name).open('w', encoding='utf-8') as handle:
            for item in items:
                handle.write(json.dumps(item) + '\n')

    dump('predictions.jsonl', main)
    dump('diagnostic_predictions.jsonl', [*diag, *({**s, 'diagnostic': 'dijkstra_cost_sensitivity'} for s in sens)])
    dump('replay_evidence.jsonl', [{'task_id': p['task_id'], 'method': p['method'], 'seed': p['seed'],
                                    'replay_validity': p['replay_validity'],
                                    'successful_path_count': p['successful_path_count'],
                                    'minimization': p['minimization'],
                                    'evidence_action_ids': [c['evidence_action_ids'] for c in p['candidates']]}
                                   for p in main])
    seed_rows = metric_rows(main, labels, index)
    task_rows = task_level(seed_rows)
    variant_rows = task_level(metric_rows([p for p in diag if p['method'] in VARIANTS], labels, index))
    exploratory_rows = task_level(metric_rows([p for p in diag if p['method'] == 'q_learning_exploratory'], labels, index))
    sensitivity_rows = task_level(metric_rows([{**s, 'method': 'dijkstra:' + s['cost_variant']} for s in sens],
                                              labels, index)) if sens else []
    write_csv(out / 'per_seed_metrics.csv', seed_rows)
    write_csv(out / 'per_task_metrics.csv', task_rows)
    write_csv(out / 'method_comparison.csv', comparison(task_rows, MAIN_METHODS, lambda r: 'all',
                                                        'macro_over_tasks', 'group'))
    write_csv(out / 'per_structural_cluster_metrics.csv', comparison(task_rows, MAIN_METHODS, lambda r: r['cluster'],
                                                                     'macro_over_tasks_within_cluster', 'cluster'))
    write_csv(out / 'diagnostic_variants.csv', comparison(variant_rows, VARIANTS, lambda r: 'all', 'macro_over_tasks', 'group')
              + comparison(exploratory_rows, ('q_learning_exploratory',), lambda r: 'all', 'macro_over_tasks', 'group'))
    if sensitivity_rows:
        names = sorted({r['method'] for r in sensitivity_rows})
        write_csv(out / 'dijkstra_sensitivity.csv', comparison(sensitivity_rows, names, lambda r: 'all',
                                                               'macro_over_tasks', 'group'))
    stability = []
    for task_id in sorted({p['task_id'] for p in main}):
        rankings = [p['extended_ranking_keys'] for p in main if p['task_id'] == task_id and p['method'] == 'q_learning']
        stability.append({'task_id': task_id, 'training_seeds': len(rankings), **ev.seed_stability(rankings)})
    write_csv(out / 'seed_stability.csv', stability)
    (out / 'frozen_config.json').write_text(json.dumps({**config, 'status': 'draft_not_frozen',
                                                        'tuned_on': config['tuning_splits']}, indent=2),
                                                  encoding='utf-8')
    names = ('predictions.jsonl', 'diagnostic_predictions.jsonl', 'replay_evidence.jsonl', 'per_seed_metrics.csv',
             'per_task_metrics.csv', 'method_comparison.csv', 'per_structural_cluster_metrics.csv',
             'diagnostic_variants.csv', 'seed_stability.csv', 'frozen_config.json')
    names = tuple(n for n in names if (out / n).exists())
    greedy_exploration = sum(p['action_counts']['exploration'] for p in main if p['method'] == 'q_learning')
    run_manifest = {
        'run_id': run_id, 'phase': 'development', 'sealed_test_run': False, 'test_labels_read': False,
        'protocol_sha256': sha(PROTOCOL_RUN / 'protocol.json'),
        'requalification_summary_sha256': sha(REQUALIFICATION / 'summary.json'),
        'metric_amendment_sha256': sha(AMENDMENT), 'ground_truth_contract_sha256': sha(CONTRACT),
        'source_fingerprints': {f: sha(ROOT / f) for f in SOURCE_FILES},
        'versions': {'action_model': first_env.action_model_version, 'reward_contract': reward_contract(first_env)['version'],
                     'prediction_schema': pr.SCHEMA_VERSION, 'qlearning_algorithm': 'QLearningAgent (tabular, unchanged)',
                     'dependency_slice_sha256': config['dependency_slice_sha256']},
        'primary_evaluation': {'epsilon': 0.0, 'exploratory_actions_in_primary': greedy_exploration},
        'seeds': config['q_learning']['seeds'], 'evaluation_seeds': config['q_learning']['evaluation_seeds'],
        'weights': config['weights'], 'tasks': [{'task_id': t['task_id'], 'split': s} for s, t in tasks],
        'seconds_per_task': timing, 'slice_by_task': slices, 'published': False, 'files': {n: sha(out / n) for n in names}}
    (out / 'run_manifest.json').write_text(json.dumps(run_manifest, indent=2), encoding='utf-8')
    (out / 'README.md').write_text(
        f"# Choke-point predictor run {run_id}\n\nPhase: development (train/development only). Weights, costs and K are "
        "a draft and are not frozen. Test split not read. Predictions contain no labels; metrics were joined from the "
        "development label file. Primary Q-learning evaluation is greedy (epsilon 0); exploratory rollouts are in "
        "diagnostic_predictions.jsonl and excluded from primary metrics. Lists hold at most K candidates and are never "
        "padded; Precision@K divides by K. Q-learning, reward and action model are unchanged.\n", encoding='utf-8')
    print(out)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--phase', choices=['development'], default='development')
    parser.add_argument('--task-index', type=int, help='index into the train+development task list')
    parser.add_argument('--seeds', type=int, nargs='*')
    parser.add_argument('--episodes', type=int)
    parser.add_argument('--weights', type=float, nargs=3, metavar=('COVERAGE', 'FREQUENCY', 'CENTRALITY'))
    parser.add_argument('--no-sensitivity', action='store_true')
    run(parser.parse_args(argv))


if __name__ == '__main__':
    main()
