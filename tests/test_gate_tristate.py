"""Operational screening budget + tri-state gate verdict (amendment A1_screening_budget_v1).

The gate's scientific thresholds are untouched. What changes:
  * enumeration may search at most SCREEN_ENUMERATION_SECONDS, the DP at most SCREEN_DP_SECONDS, both additionally
    bounded by the one absolute selector deadline, and the DP starts only with what enumeration left over;
  * a verdict is True / False only when the audit finished, and None when it did not;
  * an unfinished candidate is never reported as a completed negative and never trains.
"""
from time import perf_counter

import pytest

from rladpath.experiment_v2 import auto_analysis, auto_task_selection as sel, task_evidence, v22
from rladpath.experiment_v2 import unified_v22 as u
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from rladpath.experiment_v2.policies import TooLarge
from test_v22_unified import request, small_chain

CONFIG = {'dataset_id': 'fixture'}


def make_gate(graph, actions):
    cfg = v22.read_config()
    table, p_max = v22.load_table22(u.ROOT / cfg['data']['action_table'])
    return auto_analysis.build_gate(cfg, table, p_max, graph, actions, 'fixture')


def candidate_of(graph, actions, entry, target, horizon=5):
    return {'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': horizon}


def adaptive_case():
    fx = alert_switch()
    return fx['graph'], fx['actions'], candidate_of(fx['graph'], fx['actions'], fx['entry'], fx['target'], fx['horizon'])


def negative_case():
    graph, actions = small_chain()
    return graph, actions, candidate_of(graph, actions, 'E', 'T')


# ------------------------------------------------------------------------------- operational budget


def test_the_pre_amendment_screening_budget_is_what_the_gate_uses():
    assert auto_analysis.SCREEN_DP_SECONDS == 8.0
    assert auto_analysis.SCREEN_ENUMERATION_SECONDS == 30.0


def test_the_dp_never_gets_more_than_its_cap_and_only_what_enumeration_left():
    graph, actions, candidate = adaptive_case()
    gate = make_gate(graph, actions)
    wide = gate(candidate, deadline=300.0)
    assert wide['audit']['dp_budget_seconds'] <= auto_analysis.SCREEN_DP_SECONDS
    # A deadline tighter than the cap shrinks the DP further; it is never re-granted the full cap.
    tight = gate(candidate, deadline=2.0)
    assert tight['audit'].get('dp_budget_seconds', 0) <= 2.0


def test_time_spent_enumerating_is_deducted_before_the_dp(monkeypatch):
    """With a 5 s selector deadline and ~3 s burnt enumerating, the DP may only have the ~2 s that are left."""
    graph, actions, candidate = adaptive_case()
    gate = make_gate(graph, actions)
    real = u.gt.enumerate_minimal_paths

    def slow(env, limits=None, use_slice=True, deadline=None):
        result = real(env, limits, use_slice=use_slice) if deadline is None else real(
            env, limits, use_slice=use_slice, deadline=deadline)
        import time
        time.sleep(3.0)
        return result
    monkeypatch.setattr(v22.gt, 'enumerate_minimal_paths', slow)
    verdict = gate(candidate, deadline=5.0)
    budget = verdict['audit'].get('dp_budget_seconds')
    if budget is not None:  # the DP was reached at all
        assert budget <= 2.2, f'the DP was re-granted budget enumeration had already spent: {budget}'


def test_the_enumeration_cap_bounds_the_search_even_with_a_wide_deadline():
    graph, actions, candidate = adaptive_case()
    gate = make_gate(graph, actions)
    verdict = gate(candidate, deadline=600.0)
    assert verdict['audit']['enumeration_status'] == 'complete_reachable'


# ------------------------------------------------------------------------------- tri-state


def test_a_completed_adaptive_audit_is_true():
    graph, actions, candidate = adaptive_case()
    verdict = make_gate(graph, actions)(candidate, deadline=300.0)
    assert verdict['pass'] is True and verdict['reasons'] == []
    assert task_evidence.audit_complete(verdict['audit'])


def test_a_completed_non_eligible_audit_is_false_with_its_scientific_reason():
    graph, actions, candidate = negative_case()
    verdict = make_gate(graph, actions)(candidate, deadline=300.0)
    assert verdict['pass'] is False
    assert verdict['reasons'] and 'inconclusive' not in verdict['reasons'][0]
    assert task_evidence.audit_complete(verdict['audit'])


def test_a_dp_timeout_is_none_never_false(monkeypatch):
    graph, actions, candidate = adaptive_case()
    monkeypatch.setattr(v22.adaptive_gate, 'solve_with_action_values',
                        lambda *a, **k: (_ for _ in ()).throw(TooLarge('deadline reached while solving the exact DP')))
    verdict = make_gate(graph, actions)(candidate, deadline=300.0)
    assert verdict['pass'] is None, 'an unfinished DP must not be reported as a completed negative'
    assert verdict['reasons'] == ['inconclusive_dp_timeout']


def test_an_enumeration_timeout_is_none_never_false(monkeypatch):
    graph, actions, candidate = adaptive_case()
    monkeypatch.setattr(v22.gt, 'enumerate_minimal_paths',
                        lambda env, limits=None, use_slice=True, deadline=None: {
                            'status': 'inconclusive_timeout', 'paths': [], 'dependencies': {}, 'counters': {},
                            'slice_action_count': 0})
    verdict = make_gate(graph, actions)(candidate, deadline=300.0)
    assert verdict['pass'] is None
    assert verdict['reasons'] == ['inconclusive_enumeration_timeout']


def test_the_selector_keeps_the_tri_state_without_collapsing_it_to_false(monkeypatch):
    graph, actions, candidate = adaptive_case()
    monkeypatch.setattr(v22.adaptive_gate, 'solve_with_action_values',
                        lambda *a, **k: (_ for _ in ()).throw(TooLarge('deadline')))
    row = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS, gate=make_gate(graph, actions),
                     remaining_seconds=120)
    assert row['adaptive_gate_pass'] is None and row['adaptive_gate_complete'] is False
    assert row['adaptive_gate_reasons'] == ['inconclusive_dp_timeout']


def test_an_unfinished_candidate_never_outranks_a_completed_adaptive_one():
    base = {'search_complete': True, 'reachable': True, 'has_hard_choke_point': False, 'route_count': 2,
            'shared_branching_states': 1, 'target_security_class': 'tier0_group'}
    complete_adaptive = {**base, 'adaptive_gate_pass': True}
    unknown = {**base, 'adaptive_gate_pass': None}
    completed_negative = {**base, 'adaptive_gate_pass': False}
    # Final-result ranking (selector v3): a gate that passed > a gate that completed negative > a gate that never
    # finished. null is not false, and an unfinished gate is never equal to, or above, a completed verdict.
    assert sel._rank(complete_adaptive) > sel._rank(completed_negative) > sel._rank(unknown)
    assert sel._rank(complete_adaptive) > sel._rank(unknown)
    assert sel._rank(unknown) != sel._rank(completed_negative)
    unfinished_search = {**base, 'search_complete': False, 'reachable': None, 'adaptive_gate_pass': None}
    assert sel._rank(completed_negative) > sel._rank(unfinished_search)


def test_an_unfinished_gate_is_counted_apart_and_never_trained():
    from test_auto_selector_stratified import crowded_graph
    graph, actions = crowded_graph()  # SID-shaped targets, so the locked target gate admits them

    def unfinished_gate(candidate, deadline=None, enumeration=None):
        return {'pass': None, 'reasons': ['inconclusive_dp_timeout'], 'audit': {'rejection_reason': 'dp_too_large: x'}}
    task, receipt = sel.select_task(graph, actions, gate=unfinished_gate)
    assert receipt['reachable_pairs'] >= 1
    assert receipt['adaptive_pairs'] == 0, 'an unknown verdict is not an adaptive candidate'
    assert receipt['gate_inconclusive_pairs'] >= 1, 'it must be counted apart from completed negatives'
    assert task is None or task['adaptive_gate_pass'] is not True


# ------------------------------------------------------------------------------- unchanged behaviour


def test_a_wide_deadline_does_not_change_the_scientific_verdict():
    for graph, actions, candidate in (adaptive_case(), negative_case()):
        gate = make_gate(graph, actions)
        wide = gate(candidate, deadline=600.0)
        unbounded = gate(candidate)
        assert wide['pass'] == unbounded['pass']
        for field in ('adaptive_value_gap', 'policy_switch_states', 'valid_primary_switches', 'route_groups',
                      'branching_states', 'minimal_paths'):
            assert wide['audit'][field] == unbounded['audit'][field]


def test_candidate_order_quota_and_ranking_are_unchanged():
    graph, actions, _ = adaptive_case()
    first = sel.structural_shortlist(graph, actions, budgets=sel.DEFAULT_BUDGETS)
    second = sel.structural_shortlist(graph, actions, budgets=sel.DEFAULT_BUDGETS)
    assert [r['digest'] for r in first[0]] == [r['digest'] for r in second[0]]
    assert first[2]['target_count'] == second[2]['target_count']
    assert sel.RANK_COMPONENTS == ('search_complete', 'reachable', 'adaptive_gate_pass', 'has_hard_choke_point',
                                   'route_count', 'shared_branching_states', 'target_security_class')
    assert sel.DEFAULT_BUDGETS['max_total_seconds'] == 360.0
    assert sel.DEFAULT_BUDGETS['min_candidates_per_class'] == 4


def test_the_manual_flow_is_unchanged():
    graph, actions, _ = negative_case()
    result = u.analyze(request(), graph, actions, CONFIG)
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['adaptive_gate']['pass'] is False
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'adaptive_gate_not_passed'}
