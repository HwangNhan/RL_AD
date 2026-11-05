"""Selector v3: candidate classes and the retry/scheduling queue.

Two different orderings live in the selector and they must never be mixed:

  * FINAL-RESULT ranking (`auto_task_selection._rank`): which candidate becomes the exact selected task. Only a
    complete, reachable search qualifies; a gate that passed beats one that completed negative, which beats one that
    never finished.
  * RETRY / SCHEDULING priority (this module): which candidate deserves more work. A candidate whose exact work was
    cut off but that shows structural signs of an adaptive opportunity (`adaptive_potential`) is kept ahead of a
    verified single-route fallback, so a cheap one-route answer cannot make the selector forget it.

Everything here is a pure function of the survey rows. It reads no Q-table, no training outcome, no display name;
a class never decides reachability and never turns an unfinished search into a negative.
"""
from __future__ import annotations

CLASS_ORDER = ('adaptive_verified', 'adaptive_potential', 'path_verified_multi_route_non_adaptive',
               'path_verified_single_route', 'inconclusive_without_adaptive_signal', 'complete_unreachable')
PRIORITY = {name: index for index, name in enumerate(CLASS_ORDER)}

# Structural signals of an adaptive opportunity and their fixed weights. They only order work inside a class.
SIGNAL_WEIGHTS = {'multiple_bounded_paths': 3, 'shared_branching': 3, 'gate_inconclusive': 3, 'route_group_proxy': 2,
                  'action_type_diversity': 1, 'internal_dependency': 1}


def _gate_cut_off(row):
    """The gate was asked and did not finish. An absent key means it was never requested (not an unknown)."""
    return row.get('adaptive_gate_complete') is False


def _witness_signals(row, actions):
    paths = [list(path) for path in (row.get('_witness_paths') or [])]
    out = []
    if paths and min(len(path) for path in paths) >= 3:
        out.append('internal_dependency')  # a transition that is neither the entry's first move nor the final one
    if paths and actions:
        types = {actions[a].get('type') for path in paths for a in path if a in actions}
        if len(types) >= 2:
            out.append('action_type_diversity')
    return out


def adaptive_signals(row, actions=None):
    """Names of the structural signals present on a survey row (empty list = none)."""
    out = []
    if int(row.get('bounded_path_count') or 0) >= 2:
        out.append('multiple_bounded_paths')
    if int(row.get('shared_branching_actions') or 0) > 0 or int(row.get('shared_branching_states') or 0) > 0:
        out.append('shared_branching')
    if int(row.get('route_count') or 0) >= 2:
        out.append('route_group_proxy')
    if row.get('search_complete') and row.get('reachable') is True and _gate_cut_off(row):
        out.append('gate_inconclusive')
    out.extend(_witness_signals(row, actions))
    return [name for name in SIGNAL_WEIGHTS if name in out]


def signal_weight(signals):
    return sum(SIGNAL_WEIGHTS[name] for name in signals)


def classify(row, actions=None):
    """One of CLASS_ORDER. Unknown (unfinished search, unfinished gate) is never classed as a completed negative."""
    complete, reachable = bool(row.get('search_complete')), row.get('reachable')
    if complete and reachable is False:
        return 'complete_unreachable'
    if complete and reachable is True:
        gate = row.get('adaptive_gate_pass')
        if gate is True:
            return 'adaptive_verified'
        if gate is None and _gate_cut_off(row):
            return 'adaptive_potential'
        multi = int(row.get('route_count') or 0) >= 2 or int(row.get('shared_branching_states') or 0) > 0
        return 'path_verified_multi_route_non_adaptive' if multi else 'path_verified_single_route'
    return 'adaptive_potential' if adaptive_signals(row, actions) else 'inconclusive_without_adaptive_signal'


def annotate(row, actions=None):
    """The same row with its class and signals attached (original untouched)."""
    signals = adaptive_signals(row, actions)
    return {**row, 'candidate_class': classify(row, actions), 'adaptive_signals': signals}


def retry_queue(rows, actions=None):
    """Scheduling queue, highest priority first; ties broken by signal strength then the stable digest.

    `needs_retry` says whether more exact work could still change this candidate's verdict. Persisted in the receipt
    so a deeper profile can pick the queue up without re-deriving anything from display data.
    """
    queue = []
    for row in rows:
        signals = adaptive_signals(row, actions)
        cls = classify(row, actions)
        queue.append({
            'entry': row.get('entry'), 'target': row.get('target'), 'goal_mode': row.get('goal_mode'),
            'horizon': row.get('horizon'), 'digest': row.get('digest'),
            'candidate_class': cls, 'retry_priority': PRIORITY[cls],
            'adaptive_signals': signals, 'signal_weight': signal_weight(signals),
            'needs_retry': cls == 'adaptive_potential' or (not row.get('search_complete')) or _gate_cut_off(row),
            'search_status': row.get('search_status'), 'limited_stage': row.get('budget_exhausted_stage'),
            'gate_status': ('complete' if row.get('adaptive_gate_pass') is not None else
                            'inconclusive' if _gate_cut_off(row) else 'not_evaluated')})
    return sorted(queue, key=lambda q: (q['retry_priority'], -q['signal_weight'], str(q['digest'])))
