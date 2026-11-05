"""The candidate universe of the exhaustive Auto strategy, and the priority waves that order it.

`entry (eligible) x target (selectable) x goal mapping (supported by the pipeline)` is a finite, deterministic set. Nothing in it is
chosen by a shortlist: a pair is either in the universe or is excluded for an explicit reason code. Priority waves decide only the ORDER
in which pairs are examined; they never remove a pair.

Everything here is structural and identity-based (ids, types, entry assurance, target provenance). Display names are carried for people
to read; they never decide eligibility, scope, order or a digest. No learned quantity of any kind is read.
"""
from __future__ import annotations

from rladpath.evaluation.adsynth_discovery import stable_digest
from rladpath.experiment_v2 import task_scope
from rladpath.experiment_v2.auto_task_selection import goal_and_horizon

UNIVERSE_VERSION = 'candidate-universe-v1'
STRATEGY = 'auto_exhaustive'
STRATEGY_VERSION = 'auto-exhaustive-v1'

WAVES = ('wave1_path_and_branching', 'wave2_path_scoped_target', 'wave3_path_unscoped_target',
         'wave4_inconclusive_with_signal', 'wave5_weak_signal', 'wave6_complete_unreachable')
# What a user is told about a wave. Only a complete prescreen without any path is "not recommended".
RECOMMENDATION_LEVEL = dict(zip(WAVES, ('very_high', 'high', 'medium', 'medium', 'unknown', 'not_recommended')))
LEVEL_ORDER = ('very_high', 'high', 'medium', 'unknown', 'not_recommended')


def build_universe(graph, actions):
    """{'pairs', 'counts', 'pair_exclusions', 'excluded_entries', 'excluded_targets', 'fingerprint', 'version'} -- deterministic."""
    entries, excluded_entries = [], {}
    for node in sorted(n for n, d in graph.nodes(data=True) if d.get('type') in task_scope.ENTRY_KINDS):
        assessment = task_scope.entry_assessment(graph, actions, node)
        if assessment['eligible']:
            entries.append((node, assessment))
        else:
            excluded_entries[node] = list(assessment['rejections'])
    targets, excluded_targets = [], {}
    for node in sorted(graph.nodes, key=str):
        candidate = task_scope.target_candidate(graph, node)
        if not candidate['selectable']:
            excluded_targets[node] = ['target_not_selectable']
            continue
        goal, horizon = goal_and_horizon(graph, actions, node, {'target_security_class': candidate['security_class']})
        if goal not in task_scope.USER_GOAL_MODES:
            excluded_targets[node] = ['goal_mode_unsupported']
        elif goal == 'REPLICATION_REACHED' and candidate['type'] != 'Domain':
            excluded_targets[node] = ['goal_mode_target_mismatch']
        else:
            targets.append((node, candidate, goal, horizon))
    pairs, equal = [], 0
    for entry, assessment in entries:
        for target, candidate, goal, horizon in targets:
            if entry == target:
                equal += 1
                continue
            pairs.append({
                'digest': stable_digest({'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon}),
                'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon,
                'target_scope': candidate['target_scope'], 'target_security_class': candidate['security_class'],
                'entry_assurance': assessment['assurance'],
                # display only; excluded from the digest, the fingerprint and every ordering
                'entry_name': graph.nodes[entry].get('name', entry), 'target_name': graph.nodes[target].get('name', target)})
    scopes = {}
    for _, candidate, _, _ in targets:
        key = candidate['target_scope'] or 'unscoped'
        scopes[key] = scopes.get(key, 0) + 1
    reasons = {}
    for codes in excluded_entries.values():
        for code in codes:
            reasons[code] = reasons.get(code, 0) + 1
    excluded_target_reasons = {}
    for codes in excluded_targets.values():
        for code in codes:
            excluded_target_reasons[code] = excluded_target_reasons.get(code, 0) + 1
    return {
        'version': UNIVERSE_VERSION, 'pairs': pairs,
        'counts': {'entries_eligible': len(entries), 'entries_excluded': dict(sorted(reasons.items())),
                   'targets_selectable': len(targets), 'targets_excluded': dict(sorted(excluded_target_reasons.items())),
                   'target_scopes': dict(sorted(scopes.items())), 'pairs': len(pairs)},
        'pair_exclusions': {'entry_equals_target': equal},
        'excluded_entries': excluded_entries, 'excluded_targets': excluded_targets,
        'fingerprint': stable_digest({'version': UNIVERSE_VERSION, 'pairs': sorted(p['digest'] for p in pairs)})}


# ------------------------------------------------------------------------------------- priority waves


def priority(row):
    """Which wave a prescreened pair belongs to, and why. Orders the work; never removes a pair."""
    status = row.get('prescreen_status')
    paths = int(row.get('bounded_path_count') or 0)
    scoped = row.get('target_scope') is not None
    reasons = ['target_has_identity_scope' if scoped else 'target_without_identity_scope']
    if status == 'unreachable':
        return {'wave': 6, 'band': WAVES[5], 'reasons': ['prescreen_complete_no_path', *reasons]}
    if paths >= 1:
        reasons.insert(0, 'path_signal')
        branching = paths >= 2 or int(row.get('shared_branching_actions') or 0) > 0
        if branching:
            reasons.insert(1, 'branching_signal')
            return {'wave': 1, 'band': WAVES[0], 'reasons': reasons}
        return {'wave': 2 if scoped else 3, 'band': WAVES[1] if scoped else WAVES[2], 'reasons': reasons}
    structural = row.get('lower_bound_distance') is not None or int(row.get('dependency_slice_size') or 0) > 0
    if status == 'inconclusive' and structural:
        return {'wave': 4, 'band': WAVES[3], 'reasons': ['prescreen_inconclusive', 'structural_signal', *reasons]}
    return {'wave': 5, 'band': WAVES[4], 'reasons': ['weak_signal' if status == 'inconclusive' else 'prescreen_not_run', *reasons]}


def order_queue(rows):
    """Wave, then higher topology score, then the stable digest. Names are never consulted."""
    annotated = []
    for row in rows:
        p = priority(row)
        annotated.append({**row, 'wave': p['wave'], 'priority_band': p['band'], 'priority_reasons': p['reasons']})
    return sorted(annotated, key=lambda r: (r['wave'], -float(r.get('topology_score') or 0), r['digest']))


def order_sha256(queue):
    return stable_digest([r['digest'] for r in queue])
