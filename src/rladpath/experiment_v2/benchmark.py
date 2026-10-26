"""Statistics and mechanism tables for the V2 benchmark (paired, common random numbers)."""
from __future__ import annotations

import itertools
import math
import random
import statistics
from typing import Dict, List

from rladpath.experiment_v2.tasks import block_probability


def paired_stats(a: List[float], b: List[float], n_boot: int = 4000, seed: int = 7) -> dict:
    """Mean of a - b over the same episodes (common random numbers), its paired SE and a bootstrap 95% CI."""
    if len(a) != len(b) or not a:
        raise ValueError('paired samples must have the same non-zero length')
    diffs = [x - y for x, y in zip(a, b)]
    n = len(diffs)
    mean = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(n) if n > 1 else 0.0
    rng = random.Random(seed)
    boots = sorted(statistics.fmean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    return {'mean_diff': mean, 'paired_se': se, 'ci95': (boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]),
            'z': mean / se if se > 0 else math.inf if mean != 0 else 0.0, 'a_better_share': sum(d > 0 for d in diffs) / n,
            'episodes': n}


def sign_flip_p(diffs: List[float]) -> float:
    """Exact two-sided sign-flip test of H0: mean difference = 0 over tasks (all 2^n sign patterns)."""
    n = len(diffs)
    observed = abs(sum(diffs))
    count = 0
    for signs in itertools.product((1, -1), repeat=n):
        if abs(sum(s * d for s, d in zip(signs, diffs))) >= observed - 1e-12:
            count += 1
    return count / 2 ** n


def wilcoxon_exact_p(diffs: List[float]) -> dict:
    """Exact two-sided Wilcoxon signed-rank p-value (no ties handling beyond average ranks) and the attainable minimum."""
    nonzero = [d for d in diffs if d != 0]
    n = len(nonzero)
    if n == 0:
        return {'p': 1.0, 'n': 0, 'min_attainable_p': 1.0}
    order = sorted(range(n), key=lambda i: abs(nonzero[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(nonzero[order[j + 1]]) == abs(nonzero[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    w_plus = sum(r for r, d in zip(ranks, nonzero) if d > 0)
    total = sum(ranks)
    extreme = max(w_plus, total - w_plus)
    hits = sum(1 for signs in itertools.product((0, 1), repeat=n)
               if max(sum(r for r, s in zip(ranks, signs) if s), total - sum(r for r, s in zip(ranks, signs) if s))
               >= extreme - 1e-12)
    return {'p': hits / 2 ** n, 'n': n, 'min_attainable_p': 2 / 2 ** n}


def task_bootstrap_ci(values: List[float], n_boot: int = 10000, seed: int = 11):
    """Bootstrap 95% CI of the mean over tasks (very wide with 4 tasks; reported as exploratory)."""
    rng = random.Random(seed)
    n = len(values)
    boots = sorted(statistics.fmean(values[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    return boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]


def mechanism_rows(env, table, path: List[str], label: str) -> List[Dict]:
    """Per-action description of one static route with its modeled parameters and reference labels."""
    rows = []
    for index, action_id in enumerate(path, 1):
        action = env.actions_dict[action_id]
        params = env.get_action_params(action_id)
        record = table['rows'].get((action['type'], action.get('capability')), {})
        rows.append({'route': label, 'step': index, 'action_type': action['type'],
                     'capability': action.get('capability'), 'p_success': params.success_probability,
                     'p_detect': params.detection_probability, 'effort': params.effort_cost,
                     'alert_increment': params.alert_increment, 'retryable': params.retryable,
                     'mitre_technique': record.get('mitre_technique'), 'windows_event_id': record.get('windows_event_id'),
                     'provenance': record.get('provenance')})
    return rows


def route_summary(env, path: List[str]) -> Dict:
    params = {a: env.get_action_params(a) for a in path}
    keep = 1.0
    for p in params.values():
        keep *= 1.0 - p.detection_probability
    return {'hops': len(path), 'effort': sum(p.effort_cost for p in params.values()),
            'detection_any': 1.0 - keep,
            'block_probability': block_probability(path, params, env.v3['k_alert'], env.alert_threshold),
            'success_probability': math.prod(p.success_probability for p in params.values())}
