"""Two-tier auto selection: structural prescreen + class-stratified shortlist, then bounded exact verification.

The defect this locks down: a graph with many Tier-0 groups starved every other target class, so an adaptive
task that genuinely existed under `source_highvalue_object` was never even surveyed. Nothing here may depend on
a dataset id, a node name, a prefix, or anything Q-learning produced.
"""
import inspect

import pytest

from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-71-72-73'
# Seven Tier-0 groups, as the real ADSynth overlay has, so the quota is genuinely under pressure.
TIER0 = [f'{DOMAIN}-512', f'{DOMAIN}-516', f'{DOMAIN}-518', f'{DOMAIN}-519', f'{DOMAIN}-526',
         f'{DOMAIN}-527', 'S-1-5-32-544']
HIGH_PRIV = 'S-1-5-32-551'
HV_COMPUTER = f'{DOMAIN}-980119'      # source_highvalue_object, the lowest-ranked class
ENTRY = f'{DOMAIN}-1104'
HOP = f'{DOMAIN}-1105'
BRANCH_A = f'{DOMAIN}-1106'
BRANCH_B = f'{DOMAIN}-1107'
MERGE = f'{DOMAIN}-1108'


def crowded_graph():
    """Every Tier-0 group is reachable by a dull single chain; the high-value computer is reachable by a pair of
    routes that share a prefix and then diverge before merging --- the shape an adaptive task has."""
    nodes = {ENTRY: 'User', HOP: 'User', BRANCH_A: 'User', BRANCH_B: 'Group', MERGE: 'User',
             HV_COMPUTER: 'Computer', HIGH_PRIV: 'Group'}
    nodes.update({target: 'Group' for target in TIER0})
    edges = [(ENTRY, HOP, 'ACLCapability', 'GenericAll')]
    edges += [(HOP, target, 'ACLCapability', 'GenericAll') for target in TIER0]
    edges += [(HOP, HIGH_PRIV, 'ACLCapability', 'GenericAll')]
    # two routes to the high-value computer, sharing ENTRY->HOP then diverging and merging at MERGE
    edges += [(HOP, BRANCH_A, 'ACLCapability', 'WriteOwner'), (BRANCH_A, MERGE, 'ACLCapability', 'GenericAll'),
              (HOP, BRANCH_B, 'ACLCapability', 'GenericAll'), (BRANCH_B, MERGE, 'ACLCapability', 'GenericAll'),
              (MERGE, HV_COMPUTER, 'ACLCapability', 'GenericAll')]
    graph, actions = build_graph(nodes, edges)
    graph.nodes[HV_COMPUTER]['highvalue'] = True
    return graph, actions


def renamed(graph):
    """Same structure, every display name replaced: selection must not change."""
    for index, node in enumerate(sorted(graph.nodes)):
        graph.nodes[node]['name'] = f'OPAQUE-{index:04d}'
    return graph


def gate_passing(targets):
    passing = set(targets)
    return lambda candidate: {'pass': candidate['target'] in passing,
                              'reasons': [] if candidate['target'] in passing else ['no_shared_branching_state']}


# ------------------------------------------------------------------------------------------------ starvation


def test_many_tier0_targets_do_not_starve_the_source_highvalue_class():
    graph, actions = crowded_graph()
    candidates, _, counts = sel.structural_shortlist(graph, actions, budgets=sel.DEFAULT_BUDGETS)
    classes = {row['target_class_group'] for row in candidates}
    assert 'source_highvalue' in classes, f'the high-value class was starved: {classes}'
    assert 'tier0_high_privilege' in classes
    assert counts['target_count'] >= 8


def test_each_class_gets_its_quota_when_it_has_candidates():
    graph, actions = crowded_graph()
    candidates, _, _ = sel.structural_shortlist(graph, actions, budgets=sel.DEFAULT_BUDGETS)
    per_class = {}
    for row in candidates:
        per_class.setdefault(row['target_class_group'], []).append(row)
    assert len(per_class['source_highvalue']) >= 1
    # the quota caps how far one class can dominate
    assert len(per_class['tier0_high_privilege']) <= sel.DEFAULT_BUDGETS['max_pairs']


def test_the_adaptive_shaped_candidate_is_surveyed_and_selected():
    graph, actions = crowded_graph()
    task, receipt = sel.select_task(graph, actions, gate=gate_passing([HV_COMPUTER]))
    assert task is not None
    assert task['target'] == HV_COMPUTER, 'a gate-passing candidate must win over dull Tier-0 targets'
    assert task['adaptive_gate_pass'] is True
    assert receipt['adaptive_pairs'] >= 1
    assert receipt['outcome'] == 'selected'


def test_which_targets_are_kept_is_structural_not_node_order():
    """Many dull high-value targets sort before the branching one by identifier; the target screen must still
    keep the branching one when only a few targets fit."""
    graph, actions = crowded_graph()
    dull = [f'{DOMAIN}-90{index:04d}' for index in range(12)]  # all sort before HV_COMPUTER (-980119)
    for node in dull:
        graph.add_node(node, name=node, type='Computer', enabled=True, domain_sid='D', highvalue=True)
        graph.add_edge(HOP, node, relation='ACLCapability', rights='GenericAll')
    from rladpath.actions.action_model import build_action_candidates
    actions = build_action_candidates(graph)
    budgets = {**sel.DEFAULT_BUDGETS, 'max_targets': 6}
    candidates, screened, _ = sel.structural_shortlist(graph, actions, budgets=budgets)
    assert HV_COMPUTER in {row['target'] for row in candidates}
    dropped = [row for row in screened if row.get('exclusion_reason') == 'target_below_class_quota']
    assert dropped, 'targets left out by the quota must be reported, not silently skipped'


# ------------------------------------------------------------------------------------------------ neutrality


def test_selection_does_not_depend_on_display_names():
    graph, actions = crowded_graph()
    first, first_receipt = sel.select_task(graph, actions, gate=gate_passing([HV_COMPUTER]))
    graph2, actions2 = crowded_graph()
    second, second_receipt = sel.select_task(renamed(graph2), actions2, gate=gate_passing([HV_COMPUTER]))
    assert first['entry'] == second['entry'] and first['target'] == second['target']
    assert first_receipt['tie_break_digest'] == second_receipt['tie_break_digest']


def test_the_selector_never_reads_a_learned_quantity():
    import re
    source = inspect.getsource(sel).replace('uses_q_table_or_outcomes', '')
    for forbidden in ('q_table', 'qOverDp', 'q_over_dp', 'win_tie_loss', 'expected_return', 'seedValues',
                      't5_late_branch'):
        assert forbidden not in source, f'selector must not reference {forbidden}'
    # no hardcoded dataset id, task id or node-name prefix
    assert not re.search(r'UP_[0-9a-f]{4}|\bEX\d|\bt\d_[a-z]', source)


def test_the_prescreen_uses_no_choke_labels_or_dp_outcome():
    source = inspect.getsource(sel.prescreen)
    for forbidden in ('label_task', 'counterfactual', 'solve_with_action_values', 'audit_task22'):
        assert forbidden not in source, f'the structural prescreen must not use {forbidden}'


# ------------------------------------------------------------------------------------------------ budgets


def test_the_prescreen_and_verification_budgets_are_separate_and_bounded():
    budgets = sel.DEFAULT_BUDGETS
    assert budgets['max_targets'] == 18
    assert budgets['min_candidates_per_class'] >= 4
    assert budgets['prescreen_seconds'] <= 90
    assert budgets['verification_seconds'] <= 300
    assert budgets['max_total_seconds'] == 360.0


def test_a_deadline_already_passed_is_inconclusive_never_unreachable():
    graph, actions = crowded_graph()
    task, receipt = sel.select_task(graph, actions, budgets={**sel.DEFAULT_BUDGETS, 'max_total_seconds': 1e-9})
    assert task is None
    assert receipt['outcome'] == 'inconclusive'
    assert receipt['outcome'] != 'unreachable'
    assert receipt['stop_reason']


def test_the_deadline_reaches_the_gate(monkeypatch):
    """The gate must be told how long it has left, not called with an open-ended budget."""
    graph, actions = crowded_graph()
    seen = {}

    def gate(candidate, deadline=None):
        seen['deadline'] = deadline
        return {'pass': False, 'reasons': ['no_shared_branching_state']}
    sel.select_task(graph, actions, gate=gate)
    assert 'deadline' in seen, 'the gate was never offered a deadline'
    assert seen['deadline'] is None or seen['deadline'] > 0


def test_the_production_gate_accepts_the_deadline():
    """Otherwise the selector would silently fall back to an open-ended audit."""
    from rladpath.experiment_v2 import auto_analysis
    gate = auto_analysis.build_gate({'tasks': {'screen_max_states': 100}}, {}, 0.0, None, {}, 'any')
    assert 'deadline' in inspect.signature(gate).parameters


def test_a_gate_that_ignores_the_deadline_argument_still_works():
    """Backwards compatible: a one-argument gate keeps working."""
    graph, actions = crowded_graph()
    task, _ = sel.select_task(graph, actions, gate=lambda candidate: {'pass': True, 'reasons': []})
    assert task is not None and task['adaptive_gate_pass'] is True


def test_no_candidate_passing_the_gate_still_selects_a_reachable_task():
    graph, actions = crowded_graph()
    task, receipt = sel.select_task(graph, actions, gate=lambda candidate: {'pass': False, 'reasons': ['x']})
    assert task is not None and task['adaptive_gate_pass'] is False
    assert receipt['adaptive_pairs'] == 0
    assert receipt['reachable_pairs'] >= 1


def test_the_receipt_explains_every_prescreened_candidate():
    graph, actions = crowded_graph()
    _, receipt = sel.select_task(graph, actions, gate=gate_passing([HV_COMPUTER]))
    rows = receipt['prescreened_candidates']
    assert rows, 'the prescreen must report what it looked at'
    for row in rows:
        assert 'topology_score' in row and 'target_class_group' in row
        assert 'shortlisted' in row
        assert row['shortlisted'] or row.get('exclusion_reason')
    assert receipt['prescreen_seconds'] is not None
