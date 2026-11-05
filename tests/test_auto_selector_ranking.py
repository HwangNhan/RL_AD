"""Selector ranking and shortlist balance: an adaptive task must win, and one target may not starve the rest.

Still structural only: the injected gate here is a stand-in for the exact adaptive-opportunity gate, never a
Q-learning outcome.
"""
import pytest

from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-61-62-63'
DA = f'{DOMAIN}-512'            # tier0_group  (highest security class)
EA = f'{DOMAIN}-519'            # tier0_group
BACKUP = 'S-1-5-32-551'         # high_privilege_group (lower class)
ENTRIES = [f'{DOMAIN}-{1200 + i}' for i in range(8)]
HOP = f'{DOMAIN}-1300'
BRANCH = f'{DOMAIN}-1301'


def two_target_graph():
    """`DA` is reachable by a single chain; `BACKUP` by a branching pair that merges. DA has the higher class, so
    only a rank order that puts the gate above the class can pick the adaptive BACKUP task."""
    nodes = {ENTRIES[0]: 'User', HOP: 'User', BRANCH: 'Group', DA: 'Group', BACKUP: 'Group'}
    edges = [
        (ENTRIES[0], HOP, 'ACLCapability', 'GenericAll'),
        (HOP, DA, 'ACLCapability', 'GenericAll'),                 # single route to the tier-0 target
        (HOP, BRANCH, 'ACLCapability', 'WriteOwner'),             # branch one
        (ENTRIES[0], BRANCH, 'ACLCapability', 'GenericAll'),      # branch two
        (BRANCH, BACKUP, 'ACLCapability', 'GenericAll'),
    ]
    return build_graph(nodes, edges)


def many_entries_graph():
    """Eight eligible entries into two targets, so a global top-N slice would let one target take every slot."""
    nodes = {entry: 'User' for entry in ENTRIES}
    nodes.update({HOP: 'User', DA: 'Group', BACKUP: 'Group'})
    edges = [(HOP, DA, 'ACLCapability', 'GenericAll'), (HOP, BACKUP, 'ACLCapability', 'GenericAll')]
    edges += [(entry, HOP, 'ACLCapability', 'GenericAll') for entry in ENTRIES]
    return build_graph(nodes, edges)


def gate_for(targets):
    passing = set(targets)
    return lambda candidate: {'pass': candidate['target'] in passing,
                              'reasons': [] if candidate['target'] in passing else ['fewer_than_2_route_groups']}


# ------------------------------------------------------------------------------------------------ rank order


def test_an_adaptive_task_outranks_a_hard_choke_task_of_a_higher_target_class():
    graph, actions = two_target_graph()
    task, receipt = sel.select_task(graph, actions, gate=gate_for([BACKUP]))
    assert task is not None
    assert task['target'] == BACKUP, 'the adaptive task must win even though DA is a higher security class'
    assert task['adaptive_gate_pass'] is True
    assert receipt['adaptive_pairs'] >= 1


def test_the_rank_puts_the_gate_above_the_hard_choke_point():
    """Rank components, highest priority first, as the contract fixes them."""
    adaptive_no_choke = {'search_complete': True, 'reachable': True, 'adaptive_gate_pass': True,
                         'has_hard_choke_point': False, 'route_count': 2, 'shared_branching_states': 1,
                         'target_security_class': 'high_privilege_group', 'digest': 'a'}
    choke_not_adaptive = {'search_complete': True, 'reachable': True, 'adaptive_gate_pass': False,
                          'has_hard_choke_point': True, 'route_count': 1, 'shared_branching_states': 0,
                          'target_security_class': 'tier0_group', 'digest': 'b'}
    assert sel._rank(adaptive_no_choke) > sel._rank(choke_not_adaptive)


def test_a_task_that_is_both_adaptive_and_has_a_hard_choke_point_ranks_highest():
    both = {'search_complete': True, 'reachable': True, 'adaptive_gate_pass': True, 'has_hard_choke_point': True,
            'route_count': 2, 'shared_branching_states': 1, 'target_security_class': 'high_privilege_group',
            'digest': 'a'}
    adaptive_only = {**both, 'has_hard_choke_point': False, 'digest': 'b'}
    choke_only = {**both, 'adaptive_gate_pass': False, 'digest': 'c'}
    assert sel._rank(both) > sel._rank(adaptive_only) > sel._rank(choke_only)


def test_an_unreachable_or_incomplete_candidate_never_outranks_a_reachable_one():
    reachable = {'search_complete': True, 'reachable': True, 'adaptive_gate_pass': False,
                 'has_hard_choke_point': False, 'route_count': 1, 'shared_branching_states': 0,
                 'target_security_class': 'source_highvalue_object', 'digest': 'a'}
    unreachable = {**reachable, 'reachable': False, 'target_security_class': 'tier0_group', 'digest': 'b'}
    incomplete = {**reachable, 'search_complete': False, 'reachable': None,
                  'target_security_class': 'tier0_group', 'digest': 'c'}
    assert sel._rank(reachable) > sel._rank(unreachable)
    assert sel._rank(reachable) > sel._rank(incomplete)


def test_a_completed_non_adaptive_gate_outranks_an_inconclusive_gate():
    base = {'search_complete': True, 'reachable': True, 'has_hard_choke_point': False,
            'route_count': 2, 'shared_branching_states': 1,
            'target_security_class': 'source_highvalue_object', 'digest': 'a'}
    completed = {**base, 'adaptive_gate_pass': False}
    inconclusive = {**base, 'adaptive_gate_pass': None, 'has_hard_choke_point': True, 'digest': 'b'}
    assert sel._rank(completed) > sel._rank(inconclusive)


def test_coverage_counts_limits_inside_counterfactual_searches():
    rows = [
        {'search_status': 'complete_reachable', '_label': {'candidates': [
            {'counterfactual': {'status': 'inconclusive_timeout'}}]}},
        {'search_status': 'complete_reachable', '_label': {'candidates': [
            {'counterfactual': {'status': 'inconclusive_max_states'}}]}},
    ]
    assert sel._limit_counts(rows) == (1, 1)


# ------------------------------------------------------------------------------------------------ shortlist


def test_the_shortlist_gives_every_eligible_target_a_turn():
    """Round-robin: with a budget smaller than one target's entry list, both targets still appear."""
    graph, actions = many_entries_graph()
    budgets = {**sel.DEFAULT_BUDGETS, 'max_pairs': 4, 'max_entries_per_target': 8}
    candidates, _, counts = sel.shortlist(graph, actions, budgets=budgets)
    assert counts['target_count'] == 2 and counts['pairs_generated'] >= 8
    assert len(candidates) == 4
    targets = {row['target'] for row in candidates}
    assert targets == {DA, BACKUP}, f'one target starved the shortlist: {targets}'


def test_the_shortlist_is_deterministic():
    graph, actions = many_entries_graph()
    budgets = {**sel.DEFAULT_BUDGETS, 'max_pairs': 5}
    first, _, _ = sel.shortlist(graph, actions, budgets=budgets)
    second, _, _ = sel.shortlist(graph, actions, budgets=budgets)
    assert [row['digest'] for row in first] == [row['digest'] for row in second]


def test_the_shortlist_prefers_the_higher_target_class_without_excluding_the_other():
    graph, actions = many_entries_graph()
    candidates, _, _ = sel.shortlist(graph, actions, budgets={**sel.DEFAULT_BUDGETS, 'max_pairs': 2})
    assert candidates[0]['target'] == DA, 'the higher class should be probed first'
    assert {row['target'] for row in candidates} == {DA, BACKUP}


# ------------------------------------------------------------------------------------------------ budget


def test_running_out_of_budget_is_inconclusive_and_records_the_stage(monkeypatch):
    graph, actions = two_target_graph()
    # A deadline already in the past: the selector must stop and say so, never call it unreachable.
    task, receipt = sel.select_task(graph, actions, budgets={**sel.DEFAULT_BUDGETS, 'max_total_seconds': 1e-9})
    assert task is None
    assert receipt['outcome'] == 'inconclusive'
    assert receipt['stop_reason'] in ('max_total_seconds', 'deadline_before_first_candidate')
    assert receipt['outcome'] != 'unreachable'


def test_the_receipt_reports_the_rank_components_of_the_selected_task():
    graph, actions = two_target_graph()
    task, receipt = sel.select_task(graph, actions, gate=gate_for([BACKUP]))
    components = receipt['selected_rank_components']
    assert components['adaptive_gate_pass'] is True
    assert components['search_complete'] is True and components['reachable'] is True
    assert 'route_count' in components and 'target_security_class' in components
    assert receipt['uses_q_table_or_outcomes'] is False
    for field in ('target_count', 'pairs_generated', 'shortlisted_pairs', 'complete_pairs', 'reachable_pairs',
                  'adaptive_pairs', 'inconclusive_pairs', 'elapsed_seconds', 'stop_reason'):
        assert field in receipt, f'receipt is missing {field}'
    assert receipt['selection_classification'] == 'adaptive_verified'
    assert receipt['selection_purpose'] == 'adaptive_comparison'
    for field in ('selection_scope', 'not_evaluated_pairs', 'timeout_pairs', 'state_limit_pairs'):
        assert field in receipt


@pytest.mark.parametrize('forbidden', ['q_table', 'qOverDp', 'win_tie_loss', 'expected_return', 'seedValues'])
def test_the_selector_source_never_mentions_a_learned_quantity(forbidden):
    """The purity flag `uses_q_table_or_outcomes` names a Q-table by design; everything else must be absent."""
    import inspect
    source = inspect.getsource(sel).replace('uses_q_table_or_outcomes', '')
    assert forbidden not in source
