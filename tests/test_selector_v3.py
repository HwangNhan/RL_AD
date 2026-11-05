"""GD2 / selector v3.

Two orderings that must never be mixed:
  * FINAL-RESULT ranking (`_rank`): only a complete, reachable candidate can be the exact selected task; a gate that
    passed beats a gate that completed negative, which beats a gate that never finished (null != false).
  * RETRY/SCHEDULING priority (`candidate_classes`): which candidate deserves more work. An adaptive-potential
    candidate is kept in the retry queue and is not displaced by a verified single-route fallback.
Structural only: nothing here reads a Q-table, a training result or a display name.
"""
import json
import random
from collections import Counter

import pytest

from rladpath.experiment_v2 import auto_task_selection as sel
from test_auto_selector_ranking import BACKUP, DA, ENTRIES, HOP, many_entries_graph, two_target_graph
from test_auto_selector_stratified import crowded_graph

from rladpath.experiment_v2 import candidate_classes as classes

BASE = {'search_complete': True, 'reachable': True, 'has_hard_choke_point': False, 'route_count': 2,
        'shared_branching_states': 1, 'target_security_class': 'tier0_group', 'digest': 'd'}


def row(**kw):
    return {**BASE, **kw}


# ------------------------------------------------------------------------------------- version


def test_the_selector_version_is_v3():
    assert sel.SELECTOR_VERSION == 'auto-task-selection-v3'


# ------------------------------------------------------------------------------------- final-result ranking


def test_final_rank_adaptive_true_beats_completed_false_beats_unknown():
    adaptive, negative, unknown = (row(adaptive_gate_pass=True), row(adaptive_gate_pass=False),
                                   row(adaptive_gate_pass=None))
    assert sel._rank(adaptive) > sel._rank(negative) > sel._rank(unknown)


def test_null_is_not_false_in_the_final_rank():
    assert sel._rank(row(adaptive_gate_pass=None)) != sel._rank(row(adaptive_gate_pass=False))


def test_among_completed_negatives_multi_route_or_shared_branching_beats_single_route():
    single = row(adaptive_gate_pass=False, route_count=1, shared_branching_states=0)
    multi = row(adaptive_gate_pass=False, route_count=2, shared_branching_states=0)
    branching = row(adaptive_gate_pass=False, route_count=1, shared_branching_states=2)
    assert sel._rank(multi) > sel._rank(single)
    assert sel._rank(branching) > sel._rank(single)


def test_a_completed_adaptive_candidate_always_outranks_an_unfinished_one():
    unfinished = row(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=9,
                     shared_branching_states=9)
    assert sel._rank(row(adaptive_gate_pass=True, route_count=1, shared_branching_states=0)) > sel._rank(unfinished)
    assert sel._rank(row(adaptive_gate_pass=False)) > sel._rank(unfinished)


def test_ranking_is_deterministic_under_input_order():
    rows = [row(adaptive_gate_pass=g, route_count=r, digest=f'{g}{r}')
            for g in (True, False, None) for r in (1, 2, 3)]
    expected = sorted(rows, key=sel._rank, reverse=True)
    for seed in range(5):
        shuffled = list(rows)
        random.Random(seed).shuffle(shuffled)
        assert [r['digest'] for r in sorted(shuffled, key=sel._rank, reverse=True)] == \
               [r['digest'] for r in expected]


def test_an_unknown_gate_still_selects_an_exact_task_but_is_never_called_adaptive():
    graph, actions = two_target_graph()
    task, receipt = sel.select_task(graph, actions, gate=lambda c: {'pass': None, 'reasons': ['inconclusive_dp_timeout']})
    assert task is not None and task['adaptive_gate_pass'] is None
    assert receipt['adaptive_pairs'] == 0 and receipt['gate_inconclusive_pairs'] >= 1


# ------------------------------------------------------------------------------------- six classes


def test_there_are_exactly_six_classes_in_the_scheduling_order():
    assert classes.CLASS_ORDER == (
        'adaptive_verified', 'adaptive_potential', 'path_verified_multi_route_non_adaptive',
        'path_verified_single_route', 'inconclusive_without_adaptive_signal', 'complete_unreachable')


@pytest.mark.parametrize('kwargs, expected', [
    (dict(adaptive_gate_pass=True), 'adaptive_verified'),
    (dict(adaptive_gate_pass=False, route_count=3), 'path_verified_multi_route_non_adaptive'),
    (dict(adaptive_gate_pass=False, route_count=1, shared_branching_states=2), 'path_verified_multi_route_non_adaptive'),
    (dict(adaptive_gate_pass=False, route_count=1, shared_branching_states=0), 'path_verified_single_route'),
    (dict(adaptive_gate_pass=None, adaptive_gate_complete=False), 'adaptive_potential'),   # gate cut off
    (dict(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0, shared_branching_states=0,
          bounded_path_count=3), 'adaptive_potential'),                                    # exact cut off, branching seen
    (dict(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0, shared_branching_states=0,
          shared_branching_actions=2), 'adaptive_potential'),
    (dict(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0, shared_branching_states=0),
     'inconclusive_without_adaptive_signal'),
    (dict(reachable=False, adaptive_gate_pass=None, route_count=0, shared_branching_states=0), 'complete_unreachable'),
])
def test_classification(kwargs, expected):
    assert classes.classify(row(**kwargs)) == expected


def test_a_gate_that_was_never_requested_is_not_an_adaptive_potential():
    """No gate injected => the key is absent. That is 'not evaluated', not 'gate cut off'."""
    assert classes.classify(row(adaptive_gate_pass=None, route_count=1, shared_branching_states=0)) \
        == 'path_verified_single_route'


def test_unknown_is_never_classified_as_a_completed_negative():
    cut = row(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0, shared_branching_states=0)
    assert classes.classify(cut) not in ('complete_unreachable', 'path_verified_single_route',
                                         'path_verified_multi_route_non_adaptive')


# ------------------------------------------------------------------------------------- retry queue


def entry_row(name, **kw):
    return row(entry=f'E-{name}', target=f'T-{name}', goal_mode='OBJECT_CONTROL', horizon=8, digest=name, **kw)


def test_adaptive_potential_is_scheduled_before_a_single_route_fallback():
    rows = [entry_row('single', adaptive_gate_pass=False, route_count=1, shared_branching_states=0),
            entry_row('potential', search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                      shared_branching_states=0, bounded_path_count=3, search_status='inconclusive_max_states')]
    queue = classes.retry_queue(rows)
    assert [q['digest'] for q in queue] == ['potential', 'single']
    assert queue[0]['candidate_class'] == 'adaptive_potential' and queue[0]['needs_retry'] is True
    assert queue[1]['needs_retry'] is False


def test_the_retry_queue_follows_the_full_scheduling_order_and_is_deterministic():
    spec = {
        'verified': dict(adaptive_gate_pass=True),
        'potential': dict(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                          shared_branching_states=0, bounded_path_count=2),
        'multi': dict(adaptive_gate_pass=False, route_count=2),
        'single': dict(adaptive_gate_pass=False, route_count=1, shared_branching_states=0),
        'nosignal': dict(search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                         shared_branching_states=0),
        'unreach': dict(reachable=False, adaptive_gate_pass=None, route_count=0, shared_branching_states=0)}
    rows = [entry_row(name, **kw) for name, kw in spec.items()]
    want = ['verified', 'potential', 'multi', 'single', 'nosignal', 'unreach']
    for seed in range(6):
        shuffled = list(rows)
        random.Random(seed).shuffle(shuffled)
        assert [q['digest'] for q in classes.retry_queue(shuffled)] == want


def test_inside_adaptive_potential_more_signals_come_first_then_the_digest():
    weak = entry_row('b', search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                     shared_branching_states=0, bounded_path_count=2)
    strong = entry_row('c', search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                       shared_branching_states=0, bounded_path_count=3, shared_branching_actions=2)
    tie = entry_row('a', search_complete=False, reachable=None, adaptive_gate_pass=None, route_count=0,
                    shared_branching_states=0, bounded_path_count=2)
    assert [q['digest'] for q in classes.retry_queue([weak, strong, tie])] == ['c', 'a', 'b']


def test_queue_entries_carry_the_metadata_deep_retry_needs():
    q = classes.retry_queue([entry_row('x', search_complete=False, reachable=None, adaptive_gate_pass=None,
                                       route_count=0, shared_branching_states=0, bounded_path_count=2,
                                       search_status='inconclusive_max_states', budget_exhausted_stage='enumeration')])[0]
    for key in ('entry', 'target', 'goal_mode', 'horizon', 'digest', 'candidate_class', 'retry_priority',
                'adaptive_signals', 'signal_weight', 'needs_retry', 'limited_stage', 'search_status'):
        assert key in q
    assert q['limited_stage'] == 'enumeration' and q['search_status'] == 'inconclusive_max_states'
    assert 'multiple_bounded_paths' in q['adaptive_signals']


# ------------------------------------------------------------------------------------- selector integration


def split_gate(false_for, none_for):
    """Completed negative for every target except `none_for`, whose gate never finishes."""
    def gate(candidate, deadline=None, enumeration=None):
        if candidate['target'] in none_for:
            return {'pass': None, 'reasons': ['inconclusive_dp_timeout'], 'audit': {'rejection_reason': 'dp_too_large: x'}}
        return {'pass': False, 'reasons': ['fewer_than_2_route_groups']}
    return gate


def test_the_receipt_persists_the_retry_queue_for_deep_execution():
    graph, actions = two_target_graph()
    _, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}))
    queue = receipt['retry_queue']
    assert queue and queue[0]['candidate_class'] == 'adaptive_potential' and queue[0]['target'] == BACKUP
    assert receipt['retry_policy'] == {'retry_capable': False, 'profile': 'standard', 'deep_execution': False}
    assert receipt['retry_pending_count'] >= 1 and receipt['selection_final'] is True
    classes_seen = {row['candidate_class'] for row in receipt['considered_pairs']}
    assert 'adaptive_potential' in classes_seen and 'path_verified_single_route' in classes_seen
    json.dumps(receipt)  # serialisable


def test_standard_profile_budgets_are_not_changed_by_v3():
    assert sel.DEFAULT_BUDGETS['max_states_per_pair'] == 20000 and sel.DEFAULT_BUDGETS['max_seconds_per_pair'] == 8.0
    assert sel.DEFAULT_BUDGETS['max_pairs'] == 12


def test_selection_does_not_end_at_a_single_route_while_adaptive_potential_remains_and_retry_is_possible():
    graph, actions = two_target_graph()
    task, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}), retry_capable=True)
    assert task is not None and task['target'] == DA            # exact fallback is kept, not discarded
    assert receipt['selection_final'] is False
    assert receipt['stop_reason'] == 'pending_adaptive_potential_retry'
    assert receipt['retry_queue'][0]['target'] == BACKUP


def test_a_retry_runner_can_promote_adaptive_potential_over_the_single_route_fallback():
    graph, actions = two_target_graph()
    seen = []

    def runner(entries):
        seen.append([e['target'] for e in entries])
        return [{**e, 'adaptive_gate_pass': True, 'adaptive_gate_complete': True, 'adaptive_gate_reasons': []}
                for e in entries]
    task, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}), retry_capable=True,
                                    retry_runner=runner)
    assert len(seen) == 1 and set(seen[0]) == {BACKUP}, 'only adaptive_potential candidates are retried, once'
    assert task['target'] == BACKUP and task['adaptive_gate_pass'] is True
    assert receipt['selection_final'] is True and receipt['retry_queue'][0]['candidate_class'] == 'adaptive_verified'


def test_without_retry_capability_the_standard_selection_is_final_and_unchanged():
    graph, actions = two_target_graph()
    task, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}))
    assert task is not None and receipt['selection_final'] is True and receipt['stop_reason'] != 'pending_adaptive_potential_retry'


def test_an_unfinished_search_is_never_promoted_to_an_exact_selected_task(monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})
    graph, actions = crowded_graph()
    task, receipt = sel.select_task(graph, actions)
    assert task is None and receipt['outcome'] == 'inconclusive'
    assert receipt['selected'] is None
    assert receipt['verified_witness'] is not None            # GD1: replayed witness => verified_path_partial
    assert receipt['retry_queue'] and all(q['needs_retry'] for q in receipt['retry_queue'])


# ------------------------------------------------------------------------------------- shortlist diversity


def fake_prescreen(favoured):
    """Scores that would let one entry take every slot if the shortlist only looked at topology."""
    def prescreen(graph, actions, candidate, *, budgets, slice_cache=None, remaining_seconds=None):
        score = 30 if candidate['entry'] == favoured else 5
        return {**candidate, 'dependency_slice_size': 3, 'bounded_path_count': 2, 'shared_branching_actions': 1,
                'shortest_path_length': 2, 'prescreen_status': 'found', 'topology_score': score, '_witness_paths': []}
    return prescreen


def shortlist_with(monkeypatch, limit, favoured=ENTRIES[0]):
    graph, actions = many_entries_graph()
    monkeypatch.setattr(sel, 'prescreen', fake_prescreen(favoured))
    budgets = {**sel.DEFAULT_BUDGETS, 'max_pairs': limit, 'max_entries_per_target': 8}
    return sel.structural_shortlist(graph, actions, budgets=budgets)


def test_round_one_takes_at_most_one_candidate_per_entry(monkeypatch):
    picked, _, counts = shortlist_with(monkeypatch, 4)
    entries = [c['entry'] for c in picked]
    assert len(picked) == 4 and len(set(entries)) == 4, f'one entry took several slots: {Counter(entries)}'
    assert counts['shortlist_diversity']['max_per_entry'] == 1


def test_round_two_allows_at_most_two_candidates_per_entry(monkeypatch):
    picked, _, counts = shortlist_with(monkeypatch, 10)
    per_entry = Counter(c['entry'] for c in picked)
    assert len(picked) == 10 and max(per_entry.values()) == 2
    everyone = set(ENTRIES) | {HOP}   # HOP is a low-privilege user with actions too, so nine entries exist
    assert set(per_entry) == everyone, 'every entry should appear before any entry gets a second slot'
    assert counts['shortlist_diversity']['distinct_entries'] == 9


def test_when_few_entries_exist_the_remaining_slots_are_filled_by_topology_score(monkeypatch):
    from rladpath.experiment_v2.fixtures_v22 import build_graph
    graph, actions = build_graph({ENTRIES[0]: 'User', DA: 'Group', BACKUP: 'Group'},      # exactly one entry
                                 [(ENTRIES[0], DA, 'ACLCapability', 'GenericAll'),
                                  (ENTRIES[0], BACKUP, 'ACLCapability', 'GenericAll')])
    monkeypatch.setattr(sel, 'prescreen', fake_prescreen(ENTRIES[0]))
    picked, _, counts = sel.structural_shortlist(graph, actions, budgets={**sel.DEFAULT_BUDGETS, 'max_pairs': 2})
    assert len(picked) == 2 and {c['entry'] for c in picked} == {ENTRIES[0]}
    assert counts['shortlist_diversity']['max_per_entry'] == 2


def test_shortlist_is_deterministic_and_ignores_display_names(monkeypatch):
    first = [c['digest'] for c in shortlist_with(monkeypatch, 6)[0]]
    graph, actions = many_entries_graph()
    for index, node in enumerate(sorted(graph.nodes)):
        graph.nodes[node]['name'] = f'OPAQUE-{index:03d}'
    monkeypatch.setattr(sel, 'prescreen', fake_prescreen(ENTRIES[0]))
    budgets = {**sel.DEFAULT_BUDGETS, 'max_pairs': 6, 'max_entries_per_target': 8}
    assert [c['digest'] for c in sel.structural_shortlist(graph, actions, budgets=budgets)[0]] == first
    assert [c['digest'] for c in shortlist_with(monkeypatch, 6)[0]] == first


def test_targets_stay_diverse_while_entries_are_capped(monkeypatch):
    picked, _, _ = shortlist_with(monkeypatch, 4)
    assert {c['target'] for c in picked} == {DA, BACKUP}


def test_target_class_quota_is_still_kept_under_entry_diversity():
    from test_auto_selector_stratified import HV_COMPUTER
    graph, actions = crowded_graph()
    candidates, _, _ = sel.structural_shortlist(graph, actions, budgets=sel.DEFAULT_BUDGETS)
    groups = {c['target_class_group'] for c in candidates}
    assert 'source_highvalue' in groups and 'tier0_high_privilege' in groups
    assert any(c['target'] == HV_COMPUTER for c in candidates)


# ------------------------------------------------------------------------------------- never reads learning


def test_the_selector_module_never_touches_a_learned_quantity():
    import inspect
    from rladpath.experiment_v2 import candidate_classes
    for module in (sel, candidate_classes):
        source = inspect.getsource(module).lower()
        for forbidden in ('q_table', 'qtable', 'q_over_dp', 'win_tie_loss', 'qlearning', 'trainer'):
            assert forbidden not in source.replace('uses_q_table_or_outcomes', ''), (module.__name__, forbidden)


def test_a_two_slot_shortlist_uses_a_fresh_entry_on_a_fresh_target(monkeypatch):
    picked, _, _ = shortlist_with(monkeypatch, 2)
    assert {c['target'] for c in picked} == {DA, BACKUP}
    assert len({c['entry'] for c in picked}) == 2
