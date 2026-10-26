"""Shared evaluator for choke-point rankings and the label gate that keeps the test split sealed.

Labels come only from exact ground truth (never from a predictor). The development store serves train and
development rows; the test split can be opened only by the sealed evaluator with a frozen configuration.
"""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
from statistics import mean, median

K = 3
PRIMARY_LABEL = 'hard_internal_choke_point'
PRIMARY_SCOPE = 'internal_dependency'
PRIMARY_SUBTYPE = 'permission_dependency'


class SealedSplitError(PermissionError):
    pass


class DevelopmentLabels:
    """Reads ground_truth_train_dev.json; any test request fails."""

    def __init__(self, path):
        rows = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if {r['split'] for r in rows} - {'train', 'development'}:
            raise SealedSplitError('development label file contains a non-development split')
        self.rows = {r['task_id']: r for r in rows}

    def positives(self, task_id, split):
        if split not in ('train', 'development'):
            raise SealedSplitError(f'labels for split {split!r} are sealed')
        row = self.rows[task_id]
        return {c['identity']['key'] for c in row['candidates']
                if c['scope'] == PRIMARY_SCOPE and c['label'] == PRIMARY_LABEL
                and c['identity']['subtype'] == PRIMARY_SUBTYPE}

    def universe(self, task_id):
        return {c['identity']['key'] for c in self.rows[task_id]['candidates']
                if c['scope'] == PRIMARY_SCOPE and c['identity']['subtype'] == PRIMARY_SUBTYPE}


def precision_ceiling(positive_count, k=K):
    return min(positive_count, k) / k


def task_metrics(ranked_keys, positives, k=K):
    """Metrics for one ranked list. A task without positives is not scored (None)."""
    positive_count = len(positives)
    if not positive_count:
        return None
    top = list(ranked_keys[:k])
    hits3 = [key for key in top if key in positives]
    first = next((i for i, key in enumerate(ranked_keys, 1) if key in positives), None)
    return {'positive_count': positive_count, 'precision_at_1': float(bool(ranked_keys[:1]) and ranked_keys[0] in positives),
            'precision_at_3': len(hits3) / k, 'precision_at_3_ceiling': precision_ceiling(positive_count, k),
            'recall_at_3': len(hits3) / positive_count, 'hit_at_1': float(first == 1),
            'hit_at_3': float(first is not None and first <= k), 'first_positive_rank': first,
            'ranked_candidates': len(ranked_keys)}


def jaccard(a, b):
    a, b = set(a), set(b)
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def seed_stability(rankings, k=K):
    """rankings: list of ranked key lists, one per training seed."""
    tops = [r[:k] for r in rankings]
    if len(tops) < 2:
        return {'top3_jaccard': None, 'top1_agreement': None}
    pairs = [(i, j) for i in range(len(tops)) for j in range(i + 1, len(tops))]
    top1 = [r[0] if r else None for r in rankings]
    modal = max(set(top1), key=top1.count)
    return {'top3_jaccard': mean(jaccard(tops[i], tops[j]) for i, j in pairs),
            'top1_agreement': top1.count(modal) / len(top1)}


METRIC_FIELDS = ('precision_at_1', 'precision_at_3', 'precision_at_3_ceiling', 'recall_at_3', 'hit_at_1', 'hit_at_3')


def aggregate(rows, key=lambda r: None):
    """Macro average over task rows (each row already averaged over seeds); optional grouping key."""
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    out = {}
    for group, items in groups.items():
        scored = [r for r in items if r.get('precision_at_1') is not None]
        ranks = [r['first_positive_rank'] for r in scored if r.get('first_positive_rank') is not None]
        out[group] = {'tasks': len(items), 'scored_tasks': len(scored),
                      'task_coverage': len([r for r in items if r.get('ranked_candidates')]) / len(items),
                      **{f: (mean(r[f] for r in scored) if scored else None) for f in METRIC_FIELDS},
                      'median_first_positive_rank': median(ranks) if ranks else None,
                      'replay_validity': (mean(r['replay_validity'] for r in items if r.get('replay_validity') is not None)
                                          if any(r.get('replay_validity') is not None for r in items) else None)}
    return out
