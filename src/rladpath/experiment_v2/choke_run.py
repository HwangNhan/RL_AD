"""Worker for the V2 choke-point analysis: one task per process (picklable top-level functions)."""
from __future__ import annotations

import statistics
from collections import Counter
from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import choke as ck
from rladpath.experiment_v2 import policies as pol
from rladpath.experiment_v2.action_table import load_table
from rladpath.experiment_v2.context import ROOT, build_env, prepared, read_config

RANKINGS = ('q_learning', 'dp_policy', 'bfs', 'dijkstra', 'betweenness_entry_target', 'betweenness_global',
            'min_cut', 'ground_truth', 'random')


def merge_evidence(parts):
    counts = Counter()
    for evidence in parts:
        for item in evidence:
            counts[tuple(item['actions'])] += item['weight']
    return [{'actions': list(p), 'weight': w} for p, w in sorted(counts.items())]


def internal(ranking, target):
    kept = [r for r in ranking if r['identity']['target'] != target]
    return [{**r, 'rank': i} for i, r in enumerate(kept, 1)]


def posture(cfg, table, graph, actions, task, seeds, hp, q_seeds):
    """Best attacker success rate (goal reached and not blocked) over the five methods, plus each method's rate."""
    env = build_env(cfg, table, graph, actions, task)
    bl = cfg['baselines']
    rates = {}
    bfs = pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds'])
    rates['bfs'] = pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds)['goal_rate']
    dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                  bl['planner_max_seconds'])
    rates['dijkstra'] = pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds)['goal_rate']
    rates['dijkstra_replan'] = pol.evaluate(env, pol.ReplanDijkstra(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                                    bl['replan_observes_alert']), seeds)['goal_rate']
    dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
    rates['exact_dp'] = pol.evaluate(env, pol.TablePolicy(env, dp['table']), seeds)['goal_rate']
    qrates = []
    for seed in q_seeds:
        table_q, _ = pol.train_q(env, seed, hp)
        qrates.append(pol.evaluate(env, pol.QPolicy(env, table_q), seeds)['goal_rate'])
    rates['q_learning'] = statistics.fmean(qrates)
    return {'best': max(rates.values()), 'best_method': max(rates, key=rates.get), 'rates': rates,
            'reachable_by_bfs_plan': bfs['status']}


def analyze_task(task, overrides=None):
    started = perf_counter()
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, highvalue = prepared(cfg, 'development')
    choke = {**cfg['choke'], **(overrides or {})}
    env = build_env(cfg, table, graph, actions, task)
    target = task['target']
    full = AttackPathEnv(graph, actions, task['entry'], target, task['horizon'], task.get('goal_mode', 'OBJECT_CONTROL'),
                         action_model_version='a3-capabilities-v2')
    label = gt.label_task(full, **choke['ground_truth_limits'])
    positives = ck.positives_from_label(label) if label['ground_truth_status'] == 'complete' else None
    seeds = [cfg['evaluation']['seed_base'] + 20_000_000 + i for i in range(choke['rollout_episodes'])]
    q = cfg['q_learning']
    bl = cfg['baselines']

    rankings, q_top1 = {}, []
    evidence_parts = []
    for seed in q['train_seeds']:
        table_q, _ = pol.train_q(env, seed, q)
        evidence = ck.rollout_evidence(env, pol.QPolicy(env, table_q), seeds)
        evidence_parts.append(evidence)
        single = ck.ranking_from_evidence(env.base_env, evidence)
        q_top1.append(single[0]['key'] if single else None)
    rankings['q_learning'] = ck.ranking_from_evidence(env.base_env, merge_evidence(evidence_parts))
    dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
    rankings['dp_policy'] = ck.ranking_from_evidence(env.base_env, ck.rollout_evidence(env, pol.TablePolicy(env, dp['table']),
                                                                                       seeds))
    for name, path in (('bfs', pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds']).get('path')),
                       ('dijkstra', pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                             bl['planner_max_states'], bl['planner_max_seconds']).get('path'))):
        rankings[name] = ck.ranking_from_evidence(env.base_env, [{'actions': path, 'weight': 1}] if path else [])

    dg = ck.dependency_graph(graph, env.actions_dict)
    identities = ck.identities_of(dg)
    entry = task['entry']
    rankings['betweenness_entry_target'] = ck._scores_to_ranking(
        ck.entry_target_betweenness(dg, entry, target), identities)
    rankings['betweenness_global'] = ck._scores_to_ranking(ck.global_edge_betweenness(dg), identities)
    cut = ck.minimum_cut_keys(dg, entry, target, uncuttable_target=target)
    tie = ck.entry_target_betweenness(dg, entry, target)
    rankings['min_cut'] = ck._scores_to_ranking({k: 1.0 + tie.get(k, 0.0) * 0.001 for k in cut}, identities)
    if positives is not None:
        ordered = sorted((c for c in label['candidates'] if c['scope'] == 'internal_dependency'
                          and c['identity']['subtype'] == 'permission_dependency'),
                         key=lambda c: (0 if c['label'] == 'hard_internal_choke_point' else
                                        1 if c['label'] == 'high_impact_dependency' else 2, -c['coverage'],
                                        c['identity']['key']))
        rankings['ground_truth'] = [{'rank': i, 'key': c['identity']['key'], 'identity': c['identity'],
                                     'score': c['coverage'], 'label': c['label']} for i, c in enumerate(ordered, 1)]
    else:
        rankings['ground_truth'] = []
    rankings = {k: internal(v, target) for k, v in rankings.items()}
    rankings['random'] = internal(ck.random_ranking({k: v for k, v in identities.items()}, 1), target)

    metrics = {name: ck.score_ranking(rank, positives or set(), choke['topk']) for name, rank in rankings.items()}

    # Counterfactual validation on graph clones: remove the top-k dependencies cumulatively, then measure the best
    # attacker success rate over all methods (retraining Q-learning each time).
    post_seeds = [cfg['evaluation']['seed_base'] + 40_000_000 + i for i in range(choke['posture_episodes'])]
    hp = {**q}
    baseline = posture(cfg, table, graph, actions, task, post_seeds, hp, choke['retrain_seeds'])
    after = {}
    random_draws = [internal(ck.random_ranking(identities, s), target) for s in range(5)]
    cache = {}

    def posture_for(removed_keys, env_now):
        """Posture after removing exactly this ordered set of dependencies (cached: many rankings share a prefix)."""
        key = tuple(removed_keys)
        if key not in cache:
            cache[key] = posture(cfg, table, env_now.G, env_now.actions_dict, task, post_seeds, hp,
                                 choke['retrain_seeds'])['best']
        return cache[key]

    for name in RANKINGS:
        draws = random_draws if name == 'random' else [rankings[name]]
        per_k = {k: [] for k in choke['topk']}
        removed_counts = {k: [] for k in choke['topk']}
        for ranking in draws:
            current, removed_keys = full, []
            states = {0: (current, [])}
            for index, candidate in enumerate(ranking[:max(choke['topk'])], 1):
                current = gt.counterfactual_env(current, candidate['identity'])
                removed_keys = removed_keys + [candidate['key']]
                states[index] = (current, removed_keys)
            for k in choke['topk']:
                use = min(k, len(states) - 1)  # fewer candidates than k: remove what exists
                env_now, keys = states[use]
                per_k[k].append(posture_for(keys, env_now))
                removed_counts[k].append(use)
        after[name] = {k: {'posture': statistics.fmean(per_k[k]), 'removed': statistics.fmean(removed_counts[k])}
                       for k in choke['topk']}
    return {'task_id': task['task_id'], 'target': task['target_name'], 'label_status': label['ground_truth_status'],
            'ground_truth_paths': label['successful_path_count'], 'positives': sorted(positives or []),
            'ground_truth_summary': {c['identity']['key']: [c['scope'], c['label'], c['coverage']]
                                     for c in label['candidates']}, 'rankings': {k: v[:10] for k, v in rankings.items()},
            'ranking_sizes': {k: len(v) for k, v in rankings.items()}, 'metrics': metrics, 'baseline_posture': baseline,
            'after_removal': after, 'q_top1_per_seed': q_top1, 'seconds': round(perf_counter() - started, 1)}
