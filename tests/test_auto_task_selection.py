"""Auto task selection: structural, deterministic, and blind to anything Q-learning produced.

Fixtures are tiny SID-bearing graphs so the locked entry/target semantics in choke_point_targets apply exactly as
they do on a real snapshot. No Q-learning runs here.
"""
import json

import pytest

from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-11-22-33'
DOMAIN_ADMINS = f'{DOMAIN}-512'          # Tier-0 group
ENTERPRISE_ADMINS = f'{DOMAIN}-519'      # Tier-0 group
DOMAIN_USERS = f'{DOMAIN}-513'           # excluded commodity group
BACKUP_OPERATORS = 'S-1-5-32-551'        # high-privilege, not Tier-0
LOW_USER = f'{DOMAIN}-1104'
LOW_USER_2 = f'{DOMAIN}-1105'
ADMIN_USER = f'{DOMAIN}-500'
MID_USER = f'{DOMAIN}-1106'
MID_GROUP = f'{DOMAIN}-1107'
HOST = f'{DOMAIN}-1108'


def two_route_graph():
    """Low-priv user reaches Domain Admins by two independent ACL routes that merge before the terminal."""
    nodes = {LOW_USER: 'User', MID_USER: 'User', HOST: 'Computer', MID_GROUP: 'Group',
             DOMAIN_USERS: 'Group', DOMAIN_ADMINS: 'Group'}
    edges = [(LOW_USER, MID_USER, 'ACLCapability', 'GenericAll'),
             (MID_USER, HOST, 'AdminTo'), (HOST, MID_GROUP, 'HasSession'),
             (MID_USER, MID_GROUP, 'ACLCapability', 'WriteOwner'),
             (MID_GROUP, DOMAIN_ADMINS, 'ACLCapability', 'GenericAll')]
    return build_graph(nodes, edges)


def single_route_graph():
    nodes = {LOW_USER: 'User', MID_GROUP: 'Group', DOMAIN_ADMINS: 'Group'}
    edges = [(LOW_USER, MID_GROUP, 'ACLCapability', 'GenericAll'),
             (MID_GROUP, DOMAIN_ADMINS, 'ACLCapability', 'GenericAll')]
    return build_graph(nodes, edges)


def unreachable_graph():
    nodes = {LOW_USER: 'User', MID_GROUP: 'Group', DOMAIN_ADMINS: 'Group'}
    edges = [(LOW_USER, MID_GROUP, 'ACLCapability', 'GenericAll')]
    return build_graph(nodes, edges)


# ------------------------------------------------------------------------------------------------ purity


def test_the_selector_never_reads_a_q_table_or_any_learned_outcome():
    graph, actions = single_route_graph()
    task, receipt = sel.select_task(graph, actions)
    assert receipt['uses_q_table_or_outcomes'] is False
    assert receipt['selector_version'] == sel.SELECTOR_VERSION
    # the purity flag itself names a Q-table; drop it before scanning for leaked learned quantities
    scanned = {'task': task, 'receipt': {k: v for k, v in receipt.items() if k != 'uses_q_table_or_outcomes'}}
    blob = json.dumps(scanned, default=str).lower()
    for forbidden in ('q_table', 'qtable', 'q_over_dp', 'qoverdp', 'win_tie_loss', 'expected_return', 'episode'):
        assert forbidden not in blob, f'selection output leaked a learned quantity: {forbidden}'


def test_the_selector_module_does_not_import_the_trainer_or_the_q_policy():
    import inspect
    source = inspect.getsource(sel)
    for forbidden in ('tuning_v22', 'pilot_v22', 'q_chooser', 'qfreeze', 'train('):
        assert forbidden not in source, f'selector must not depend on {forbidden}'


def test_the_same_graph_and_config_always_selects_the_same_task():
    graph, actions = two_route_graph()
    first, first_receipt = sel.select_task(graph, actions)
    second, second_receipt = sel.select_task(graph, actions)
    # Every decision field must match. Private `_`-prefixed entries carry wall-clock measurements and the exact
    # evidence objects handed to analyze; they are not part of the decision and never reach the receipt.
    decision = lambda task: {k: v for k, v in task.items() if not k.startswith('_')}  # noqa: E731
    assert decision(first) == decision(second)
    assert set(first) == set(second)
    assert first_receipt['tie_break_digest'] == second_receipt['tie_break_digest']


# ------------------------------------------------------------------------------------------------ gates


def test_a_high_value_or_tier0_entry_is_rejected():
    nodes = {ADMIN_USER: 'User', LOW_USER: 'User', MID_GROUP: 'Group', DOMAIN_ADMINS: 'Group'}
    edges = [(ADMIN_USER, MID_GROUP, 'ACLCapability', 'GenericAll'),
             (LOW_USER, MID_GROUP, 'ACLCapability', 'GenericAll'),
             (MID_GROUP, DOMAIN_ADMINS, 'ACLCapability', 'GenericAll'),
             (ADMIN_USER, DOMAIN_ADMINS, 'MemberOf')]
    graph, actions = build_graph(nodes, edges)
    graph.nodes[ADMIN_USER]['highvalue'] = True
    task, receipt = sel.select_task(graph, actions)
    assert task is not None
    assert task['entry'] != ADMIN_USER
    assert receipt['rejected_reason_counts'], 'rejections must be recorded, not silently dropped'


def test_a_disabled_entry_is_rejected():
    graph, actions = single_route_graph()
    graph.nodes[LOW_USER]['enabled'] = False
    task, receipt = sel.select_task(graph, actions)
    assert task is None or task['entry'] != LOW_USER


def test_a_commodity_group_is_never_chosen_as_the_target():
    nodes = {LOW_USER: 'User', MID_USER: 'User', DOMAIN_USERS: 'Group'}
    edges = [(LOW_USER, MID_USER, 'ACLCapability', 'GenericAll'),
             (MID_USER, DOMAIN_USERS, 'ACLCapability', 'GenericAll')]
    graph, actions = build_graph(nodes, edges)
    task, receipt = sel.select_task(graph, actions)
    assert task is None, 'no eligible target means no task, never a commodity-group fallback'
    assert receipt['candidate_pairs_considered'] == 0


def test_goal_mode_follows_the_target_security_class():
    graph, actions = single_route_graph()
    task, _ = sel.select_task(graph, actions)
    assert task['target'] == DOMAIN_ADMINS
    assert task['target_security_class'] == 'tier0_group'
    assert task['goal_mode'] == 'OBJECT_CONTROL'
    assert 1 <= task['horizon'] <= 12


def test_a_domain_object_target_uses_replication_reached():
    nodes = {LOW_USER: 'User', MID_GROUP: 'Group', DOMAIN: 'Domain'}
    edges = [(LOW_USER, MID_GROUP, 'ACLCapability', 'GenericAll'),
             (MID_GROUP, DOMAIN, 'DCSyncCapability')]
    graph, actions = build_graph(nodes, edges)
    task, _ = sel.select_task(graph, actions)
    assert task is not None and task['target'] == DOMAIN
    assert task['target_security_class'] == 'domain_object'
    assert task['goal_mode'] == 'REPLICATION_REACHED'


# ------------------------------------------------------------------------------------------------ ranking


def test_an_adaptive_task_outranks_a_single_route_task_without_using_q_results():
    """Two targets: one reachable by a single route, one with a branching pair of routes. The injected gate is the
    exact structural gate's verdict, not a learned outcome, and the adaptive target must win."""
    nodes = {LOW_USER: 'User', MID_USER: 'User', HOST: 'Computer', MID_GROUP: 'Group',
             DOMAIN_ADMINS: 'Group', ENTERPRISE_ADMINS: 'Group'}
    edges = [(LOW_USER, MID_USER, 'ACLCapability', 'GenericAll'),
             (MID_USER, HOST, 'AdminTo'), (HOST, MID_GROUP, 'HasSession'),
             (MID_USER, MID_GROUP, 'ACLCapability', 'WriteOwner'),
             (MID_GROUP, DOMAIN_ADMINS, 'ACLCapability', 'GenericAll'),
             (LOW_USER, ENTERPRISE_ADMINS, 'ACLCapability', 'GenericAll')]
    graph, actions = build_graph(nodes, edges)

    def gate(candidate):
        passed = candidate['target'] == DOMAIN_ADMINS
        return {'pass': passed, 'reasons': [] if passed else ['fewer_than_2_route_groups']}

    task, receipt = sel.select_task(graph, actions, gate=gate)
    assert task['target'] == DOMAIN_ADMINS
    assert task['adaptive_gate_pass'] is True
    assert receipt['adaptive_pairs'] >= 1


def test_without_any_adaptive_task_the_best_reachable_choke_task_is_still_selected():
    graph, actions = single_route_graph()
    task, receipt = sel.select_task(graph, actions, gate=lambda candidate: {'pass': False, 'reasons': ['no_switch']})
    assert task is not None, 'a reachable choke task must not be discarded just because the gate failed'
    assert task['adaptive_gate_pass'] is False
    assert task['reachable'] is True
    assert task['has_hard_choke_point'] is True
    assert receipt['adaptive_pairs'] == 0
    assert receipt['reachable_pairs'] >= 1


def test_an_exhausted_search_is_inconclusive_and_never_reported_as_unreachable(monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    graph, actions = single_route_graph()
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 1})
    task, receipt = sel.select_task(graph, actions)
    assert receipt['complete_pairs'] == 0
    assert receipt['inconclusive_pairs'] >= 1
    assert receipt['outcome'] == 'inconclusive'
    assert task is None or task['reachable'] is not False
    assert receipt['outcome'] != 'unreachable'


def test_a_completed_search_with_no_path_is_unreachable_not_inconclusive():
    graph, actions = unreachable_graph()
    task, receipt = sel.select_task(graph, actions)
    assert receipt['outcome'] == 'unreachable'
    assert receipt['complete_pairs'] >= 1
    assert receipt['reachable_pairs'] == 0
    assert task is None


# ------------------------------------------------------------------------------------------------ budgets / receipt


def test_the_shortlist_is_bounded_and_records_the_budget_it_used():
    graph, actions = two_route_graph()
    budgets = {**sel.DEFAULT_BUDGETS, 'max_pairs': 1}
    task, receipt = sel.select_task(graph, actions, budgets=budgets)
    assert receipt['search_budgets']['max_pairs'] == 1
    assert receipt['candidate_pairs_considered'] <= 1
    assert task is None or task['entry'] != task['target']


def test_the_receipt_carries_every_required_field():
    graph, actions = two_route_graph()
    _, receipt = sel.select_task(graph, actions)
    for field in ('selector_version', 'uses_q_table_or_outcomes', 'candidate_pairs_considered', 'complete_pairs',
                  'reachable_pairs', 'adaptive_pairs', 'inconclusive_pairs', 'selected', 'selection_reasons',
                  'rejected_reason_counts', 'search_budgets', 'tie_break_digest', 'outcome', 'considered_pairs'):
        assert field in receipt, f'task_selection receipt is missing {field}'


def test_entry_and_target_are_always_different_objects():
    graph, actions = two_route_graph()
    task, _ = sel.select_task(graph, actions)
    assert task is None or task['entry'] != task['target']


@pytest.mark.parametrize('bad', [{'max_pairs': 0}, {'max_seconds_per_pair': 0}, {'max_total_seconds': -1}])
def test_a_nonpositive_budget_is_refused(bad):
    graph, actions = single_route_graph()
    with pytest.raises(ValueError):
        sel.select_task(graph, actions, budgets={**sel.DEFAULT_BUDGETS, **bad})
