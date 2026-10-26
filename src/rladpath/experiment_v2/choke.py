"""Choke-point analysis for experiment V2 (step 6).

Candidates are normalized transition dependencies (the ground-truth identity). Rankings from the learned policy's
successful rollouts are compared with graph baselines (path betweenness, minimum cut), the static planners' routes
and the exact ground truth. Removing the top-k on a graph clone is a counterfactual validation of importance
inside the model; nothing here changes or recommends a change to a real directory.
"""
from __future__ import annotations

import random
import statistics
from collections import Counter
from typing import Dict, List

import networkx as nx

from rladpath.actions.evidence import action_dependency
from rladpath.evaluation import choke_point_evaluator as ev
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.evaluation import choke_point_predictor as pr
from rladpath.experiment_v2 import policies as pol

INF_CAPACITY = 10 ** 6


def permission_identity(action):
    dep = action_dependency(action)
    if dep is None:
        return None
    return gt.candidate_identity('permission_dependency', dep['source'], dep['target'], dep['relation'],
                                 capability=dep['capability'])


def dependency_graph(graph, actions) -> nx.DiGraph:
    """Principal graph: permission dependencies (cuttable, one per distinct identity) and MemberOf edges (fixed)."""
    dg = nx.DiGraph()
    for _, action in actions.items():
        identity = permission_identity(action)
        if identity is None:
            continue
        u, v = identity['source'], identity['target']
        if not dg.has_edge(u, v):
            dg.add_edge(u, v, keys={}, fixed=False)
        dg[u][v]['keys'][identity['key']] = identity
    for u, v, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf' and not dg.has_edge(u, v):
            dg.add_edge(u, v, keys={}, fixed=True)
    return dg


def _scores_to_ranking(scores: Dict[str, float], identities: Dict[str, dict]) -> List[dict]:
    ordered = sorted(scores, key=lambda k: (-scores[k], k))
    return [{'rank': i, 'key': k, 'identity': identities[k], 'score': scores[k]} for i, k in enumerate(ordered, 1)]


def entry_target_betweenness(dg, entry, target) -> Dict[str, float]:
    """Share of the entry->target shortest paths that use each cuttable edge (all keys of an edge share its score)."""
    scores: Dict[str, float] = {}
    if entry not in dg or target not in dg or not nx.has_path(dg, entry, target):
        return scores
    paths = list(nx.all_shortest_paths(dg, entry, target))
    use = Counter()
    for path in paths:
        for u, v in zip(path, path[1:]):
            use[(u, v)] += 1
    for (u, v), count in use.items():
        for key in dg[u][v]['keys']:
            scores[key] = count / len(paths)
    return scores


def global_edge_betweenness(dg) -> Dict[str, float]:
    values = nx.edge_betweenness_centrality(dg)
    return {key: values[(u, v)] for u, v, d in dg.edges(data=True) for key in d['keys']}


def minimum_cut_keys(dg, entry, target, uncuttable_target=None) -> Dict[str, float]:
    """Keys on the edges of one minimum entry->target edge cut (MemberOf edges, and edges into the target when
    `uncuttable_target` is set, are uncuttable so the cut lives in the same internal universe as the other rankings)."""
    if entry not in dg or target not in dg or not nx.has_path(dg, entry, target):
        return {}
    flow = nx.DiGraph()
    for u, v, d in dg.edges(data=True):
        fixed = d['fixed'] or (uncuttable_target is not None and v == uncuttable_target)
        flow.add_edge(u, v, capacity=INF_CAPACITY if fixed else 1)
    value, (reachable, non_reachable) = nx.minimum_cut(flow, entry, target)
    if value >= INF_CAPACITY:
        return {}
    scores = {}
    for u in reachable:
        for v in flow[u]:
            if v in non_reachable and flow[u][v]['capacity'] == 1:
                for key in dg[u][v]['keys']:
                    scores[key] = 1.0
    return scores


def identities_of(dg) -> Dict[str, dict]:
    return {key: ident for _, _, d in dg.edges(data=True) for key, ident in d['keys'].items()}


def ranking_from_evidence(base_env, evidence) -> List[dict]:
    if not evidence:
        return []
    primary, _ = pr.rank_candidates(base_env, evidence)
    return [{'rank': c['rank'], 'key': c['key'], 'identity': c['identity'], 'score': c['score'],
             'coverage': c['coverage'], 'visit_frequency': c['visit_frequency']} for c in primary]


def rollout_evidence(env, policy, seeds) -> List[dict]:
    """Successful rollouts only; each is reduced to its successful transitions, replayed and minimized.

    Weighting by success: a rollout that fails or is blocked contributes nothing, so a dependency's frequency is
    proportional to how often it lies on a route the policy actually completes.
    """
    counts, memo = Counter(), {}
    for seed in seeds:
        episode = pol.run_episode(env, policy, seed)
        if not episode['goal']:
            continue
        path = tuple(action for action, success, _ in episode['trace'] if success)
        if path not in memo:
            memo[path] = pr.minimize_checked(env.base_env, list(path)) if path else None
        if memo[path]:
            counts[tuple(memo[path])] += 1
    return [{'actions': list(p), 'weight': w} for p, w in sorted(counts.items())]


def random_ranking(identities, seed) -> List[dict]:
    keys = sorted(identities)
    random.Random(seed).shuffle(keys)
    return [{'rank': i, 'key': k, 'identity': identities[k], 'score': 0.0} for i, k in enumerate(keys, 1)]


def score_ranking(ranking, positives, ks=(1, 3, 5)) -> dict:
    keys = [r['key'] for r in ranking]
    out = {'returned': len(keys), 'positives': len(positives)}
    if not positives:
        return {**out, 'scored': False}
    first = next((i for i, k in enumerate(keys, 1) if k in positives), None)
    out.update(scored=True, first_positive_rank=first)
    for k in ks:
        top = keys[:k]
        found = [x for x in top if x in positives]
        out[f'precision_at_{k}'] = len(found) / k
        out[f'recall_at_{k}'] = len(found) / len(positives)
        out[f'hit_at_{k}'] = float(bool(found))
    return out


def positives_from_label(label) -> set:
    return {c['identity']['key'] for c in label['candidates'] if c['scope'] == ev.PRIMARY_SCOPE
            and c['label'] == ev.PRIMARY_LABEL and c['identity']['subtype'] == ev.PRIMARY_SUBTYPE}


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None
