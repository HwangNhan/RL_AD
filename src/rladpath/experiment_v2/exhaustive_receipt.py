"""The `task_selection` receipt of an exhaustive Auto run: additive to the legacy shape, capped, and honest about what is unconcluded."""
from __future__ import annotations

from collections import Counter

from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import candidate_universe as cu

RECEIPT_PAIR_CAP = 200   # rows kept in the human-readable tables; the full queue lives in the journal, never in the receipt
WITNESS_FROM = 5


def outcome_of_survey(result):
    """selected | unreachable | inconclusive | no_eligible_target | stopped, from a finished or stopped survey only."""
    cov = result['coverage']
    if result['status'] != 'complete':
        return 'stopped'
    if result['best'] is not None:
        return 'selected'
    if cov['universe_pairs'] == 0:
        return 'no_eligible_target'
    if cov['ladder_exhausted'] or cov['inconclusive'] or cov['not_evaluated']:
        return 'inconclusive'
    return 'unreachable'


def witness_for(graph, actions, result, universe, budgets):
    """A replayed bounded path for display only, when the survey selected nothing. Never a route, never minimal."""
    pool = [r for r in result['queue'] if r['state'] != 'complete_unreachable' and (r.get('structural_signals') or r['prescreen_status'])][:WITNESS_FROM]
    screened = []
    for record in pool:
        pair = record                                  # a queue record carries every field the prescreen needs
        try:
            screened.append(sel.prescreen(graph, actions, pair, budgets=budgets))
        except Exception:  # noqa: BLE001 - a witness is optional decoration
            continue
    verified = [{'entry': r['entry'], 'target': r['target'], 'search_status': (result['states'].get(r['digest']) or {}).get('search_status')}
                for r in result['queue']]
    return sel.verify_witness(graph, actions, [r for r in screened if r.get('bounded_path_count')], verified)


def build_receipt(result, universe, profile, budgets, *, witness=None, witness_report=None):
    """The `task_selection` receipt of an exhaustive run, shaped like the legacy one plus an `exhaustive` block (additive)."""
    cov, queue = result['coverage'], result['queue']
    outcome = outcome_of_survey(result)
    best = result['best']
    bands, states = Counter(r['priority_band'] for r in queue), Counter(r['state'] for r in queue)
    if best is None:
        classification, purpose = 'no_verified_task', None
    elif best.get('adaptive_gate_pass') is True:
        classification, purpose = 'adaptive_verified', 'adaptive_comparison'
    elif best.get('adaptive_gate_pass') is False:
        classification, purpose = 'path_verified_non_adaptive', 'path_and_choke_point'
    else:
        classification, purpose = 'path_verified_gate_unknown', 'path_and_choke_point'
    n = cov['universe_pairs']
    unconcluded = cov['inconclusive'] + cov['ladder_exhausted'] + cov.get('classification_unfinished', 0)
    return {
        'selector_version': cu.STRATEGY_VERSION, 'selection_strategy': cu.STRATEGY, 'uses_q_table_or_outcomes': False,
        'outcome': outcome, 'selection_final': result['status'] == 'complete', 'stop_reason': result['stop_reason'],
        'stopped_early': None if result['status'] == 'complete' else result['stop_reason'],
        'selection_scope': 'complete' if cov['survey_state'] == 'complete' else 'partial',
        'selection_classification': classification, 'selection_purpose': purpose,
        'selected': None if best is None else {k: best.get(k) for k in (
            'entry', 'entry_name', 'target', 'target_name', 'goal_mode', 'horizon', 'target_security_class', 'route_count',
            'choke_point_count', 'hard_choke_point_count', 'adaptive_gate_pass', 'ground_truth_status',
            # what the route count is (GD10.1): classes, never a raw ordering count unless every ordering was enumerated
            'representative_route_count', 'raw_route_count', 'raw_route_enumeration_complete', 'equivalence_contract_version', 'route_coverage',
            'completion_contract')},
        'selected_is_best_so_far': result['status'] != 'complete',
        'selection_reasons': [] if best is None else [f"exact enumeration completed ({best['search_status']})",
                                                      f"{best['route_count']} minimal route(s) replayed"],
        'target_count': universe['counts']['targets_selectable'], 'pairs_generated': n, 'candidate_pairs_considered': cov['exact_checked'],
        'shortlisted_pairs': n, 'unvisited_pairs': cov['not_evaluated'], 'not_evaluated_pairs': cov['not_evaluated'],
        'prescreened_pairs': cov['prescreened'], 'prescreen_truncated': cov['prescreened'] < n,
        'complete_pairs': cov['complete_reachable'] + cov['complete_unreachable'], 'reachable_pairs': cov['complete_reachable'],
        'adaptive_pairs': cov['adaptive_verified'], 'inconclusive_pairs': unconcluded,
        'gate_inconclusive_pairs': sum(1 for s in result['states'].values()
                                       if s.get('reachable') is True and s.get('adaptive_gate_pass') is None),
        'timeout_pairs': sum(1 for s in result['states'].values() if 'timeout' in str(s.get('search_status'))),
        'state_limit_pairs': sum(1 for s in result['states'].values() if 'max_states' in str(s.get('search_status'))),
        'retry_pending_count': cov['pending'], 'retry_policy': {'retry_capable': len(profile['ladder']) > 1, 'profile': profile['depth'],
                                                               'deep_execution': len(profile['ladder']) > 1},
        'retry_rounds': result['rounds'], 'verified_witness': witness, 'witness_replay': witness_report or {'attempted': 0, 'verified': False},
        'coverage': {'shortlist': {}, 'universe': {'pairs_generated': n, 'prescreened': cov['prescreened'], 'evaluated_exact': cov['exact_checked'],
                                                   'not_evaluated': cov['not_evaluated'], 'scope': 'full_universe'},
                     'exhaustive': cov},
        'search': result.get('search'), 'best_so_far_is_provisional': result['status'] != 'complete',
        'exhaustive': {'strategy': cu.STRATEGY, 'version': cu.STRATEGY_VERSION, 'universe_version': universe['version'],
                       'universe_fingerprint': universe['fingerprint'], 'counts': universe['counts'],
                       'pair_exclusions': universe['pair_exclusions'], 'order_sha256': result['order_sha256'],
                       'queue_bands': dict(sorted(bands.items())), 'queue_states': dict(sorted(states.items())),
                       'best_label': result['best_label'], 'best_is_final': result['best_is_final'], 'resumed': result['resumed'],
                       'excluded_entry_count': len(universe['excluded_entries']), 'excluded_target_count': len(universe['excluded_targets'])},
        'considered_pairs': [{**{k: r.get(k) for k in ('entry', 'target', 'goal_mode', 'horizon', 'candidate_class', 'priority_band', 'state',
                                                      'exact_conclusion')},
                              **{k: (result['states'].get(r['digest']) or {}).get(k) for k in (
                                  'search_status', 'reachable', 'route_count', 'adaptive_gate_pass', 'adaptive_gate_reasons',
                                  'budget_exhausted_stage', 'shared_branching_states', 'hard_choke_point_count')}}
                             for r in queue if r['digest'] in result['states']][:RECEIPT_PAIR_CAP],
        'prescreened_candidates': [{k: r.get(k) for k in ('entry', 'target', 'goal_mode', 'horizon', 'priority_band', 'prescreen_status',
                                                         'target_scope')} for r in queue[:RECEIPT_PAIR_CAP]],
        'receipt_pair_cap': RECEIPT_PAIR_CAP, 'search_budgets': dict(budgets),
        'analysis_profile': {k: profile[k] for k in ('depth', 'deep_retry', 'ladder', 'commit_margin_seconds')},
        'summary_text': summary_text(cov, outcome),
    }


def summary_text(cov, outcome):
    """The state-appropriate Vietnamese sentence. 'Khảo sát đầy đủ' only when nothing is unvisited, pending or unconcluded."""
    unconcluded = cov['inconclusive'] + cov['ladder_exhausted'] + cov.get('classification_unfinished', 0)
    if outcome == 'stopped' or cov['pending']:
        return f"Khảo sát còn {cov['pending']} ứng viên chưa xử lý."
    if outcome == 'no_eligible_target':
        return 'Không có ứng viên hợp lệ trong vũ trụ ứng viên.'
    if unconcluded:
        return f'Đã thử hết thang hiện tại; {unconcluded} ứng viên vẫn chưa kết luận.'
    return 'Đã rà toàn bộ vũ trụ ứng viên.'
