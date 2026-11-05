"""Read-only recommendations for the "Tự chọn có kiểm tra" mode: which (entry, target) pairs look most promising, by level.

A recommendation is a structural hint and never a verdict. It is built from the graph, stable identities, target provenance, entry
assurance, a cheap lower-bound distance and a tightly bounded forward search over the few best-looking pairs. No exact enumeration, no
counterfactual labelling, no gate and no learned quantity is involved, and display names decide nothing. The ranking uses the same
`candidate_universe.priority` as the exhaustive Auto survey, so the two never disagree about what "promising" means.

GD9: the universe is lazy (`lazy_universe`). Only the handful of prescreened pairs are kept as rows; every other pair is addressed by its
position in the shared structural order (closest lower bound first, ties by position = entry id then target id), so a ~1 500-node graph never
holds a list of a million pairs, a page is a slice, and a cursor is simply an offset into a stable order.
"""
from __future__ import annotations

from collections import defaultdict
from threading import Lock

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import candidate_classes as classes
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import lazy_universe as lu

VERSION = 'task-recommendations-v2'
DEFAULT_LIMIT, MAX_LIMIT = 20, 50
PRESCREEN_PAIRS = 100                      # pairs given a bounded forward search; the rest keep their cheap lower-bound order
BUDGETS = {**sel.DEFAULT_BUDGETS, 'prescreen_states_per_pair': 400, 'prescreen_seconds_per_pair': 0.05}
CACHE_SIZE = 3
LEVELS = cu.LEVEL_ORDER
_CACHE, _LOCK = {}, Lock()
NULL_CLAIMS = {'reachable': None, 'adaptive_gate_pass': None, 'choke_points': None, 'hard_choke_points': None}
FEATURE_KEYS = ('prescreen_status', 'bounded_path_count', 'shared_branching_actions', 'shortest_path_length', 'dependency_slice_size',
                'topology_score', 'lower_bound_distance')


def _proximity(distance, cap):
    return sel.WEIGHT_PROXIMITY * (cap - (cap if distance is None else min(int(distance), cap)))


def _build(graph, actions):
    lazy = lu.build_lazy_universe(graph, actions)
    cap = int(BUDGETS['max_distance'])
    index = lazy.structural_index(cap)
    finite = 0
    while finite < len(index.order) and index.distance(index.order[finite]) is not None:
        finite += 1
    chosen = list(index.order[:min(PRESCREEN_PAIRS, finite)])   # the closest pairs; the order is closest-first with ties by position
    slices, rows = {}, []
    for position in chosen:
        pair = lazy.pair_at(position)
        screened = sel.prescreen(graph, actions, {**pair, 'lower_bound_distance': index.distance(position)}, budgets=BUDGETS, slice_cache=slices)
        feats = {key: screened.get(key) for key in FEATURE_KEYS}
        verdict = cu.priority({**pair, **feats})
        rows.append((verdict['wave'], -float(feats['topology_score'] or 0), position, verdict, feats))
    rows.sort(key=lambda row: row[:3])
    counts = defaultdict(int)
    for wave, *_ in rows:
        counts[cu.RECOMMENDATION_LEVEL[cu.WAVES[wave - 1]]] += 1
    counts['unknown'] += len(lazy) - len(rows)
    return {'lazy': lazy, 'index': index, 'rows': rows, 'rest_start': len(chosen), 'prescreened': len(rows), 'cap': cap,
            'level_counts': {level: counts.get(level, 0) for level in LEVELS}}


def prepared(graph, actions):
    """The ranked universe of this graph, built once. Keyed by the graph and action-catalogue fingerprints."""
    key = (gt.graph_fingerprint(graph), gt.catalog_fingerprint(actions))
    with _LOCK:
        if key not in _CACHE:
            if len(_CACHE) >= CACHE_SIZE:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[key] = _build(graph, actions)
        return _CACHE[key]


def clear_cache():
    with _LOCK:
        _CACHE.clear()


def _item(graph, pair, verdict, feats):
    level = cu.RECOMMENDATION_LEVEL[verdict['band']]
    signals = classes.adaptive_signals({**feats, 'search_complete': False})
    return {'digest': pair['digest'], 'entry': pair['entry'], 'entry_name': graph.nodes[pair['entry']].get('name', pair['entry']),
            'target': pair['target'], 'target_name': graph.nodes[pair['target']].get('name', pair['target']),
            'goal_mode': pair['goal_mode'], 'horizon': pair['horizon'], 'target_scope': pair['target_scope'],
            'target_security_class': pair['target_security_class'], 'entry_assurance': pair['entry_assurance'],
            'level': level, 'priority_band': verdict['band'], 'reasons': list(verdict['reasons']), 'structural_signals': signals,
            'prescreen_status': feats['prescreen_status'], 'lower_bound_distance': feats['lower_bound_distance'],
            'claims': dict(NULL_CLAIMS), 'exact_evaluated': False}


def _rest_feats(data, position):
    distance = data['index'].distance(position)
    return {'prescreen_status': 'not_run', 'bounded_path_count': 0, 'shared_branching_actions': 0, 'shortest_path_length': None,
            'dependency_slice_size': 0, 'topology_score': _proximity(distance, data['cap']), 'lower_bound_distance': distance}


def page(graph, actions, *, level=None, limit=DEFAULT_LIMIT, offset=0):
    """One bounded page, best first. `level` filters; `offset` is the cursor into a stable order. Nothing here runs an exact analysis."""
    if level is not None and level not in LEVELS:
        raise ValueError(f'level must be one of {list(LEVELS)}')
    limit = max(1, min(int(limit), MAX_LIMIT))
    offset = max(0, int(offset))
    data = prepared(graph, actions)
    lazy, order = data['lazy'], data['index'].order
    scanned = [r for r in data['rows'] if level is None or cu.RECOMMENDATION_LEVEL[r[3]['band']] == level]
    rest = len(order) - data['rest_start'] if level in (None, 'unknown') else 0
    total = len(scanned) + rest
    items = []
    for place in range(offset, min(offset + limit, total)):
        if place < len(scanned):
            _, _, position, verdict, feats = scanned[place]
        else:
            position = order[data['rest_start'] + (place - len(scanned))]
            feats = _rest_feats(data, position)
            verdict = cu.priority({**lazy.pair_at(position), **feats})
        items.append(_item(graph, lazy.pair_at(position), verdict, feats))
    return {'version': VERSION, 'method': 'structural_bounded_prescreen', 'exact_evaluated': False, 'items': items, 'total': total,
            'limit': limit, 'offset': offset, 'next_offset': offset + len(items) if offset + len(items) < total else None,
            'level_counts': data['level_counts'], 'level': level,
            'universe': {'version': lazy.version, 'fingerprint': lazy.fingerprint, 'pairs': len(lazy), 'prescreened': data['prescreened']}}
