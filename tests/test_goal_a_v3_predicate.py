"""Hand-written goal predicate cases from GOAL_A_PREDICATE_SPEC.yaml."""

from dataclasses import replace

import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.model import V3Base, V3State, entry_problem, target_problem


DOMAIN = 'S-1-5-21-1-2-3'
TARGET = DOMAIN + '-512'
ENTRY = DOMAIN + '-1000'
OTHER = 'S-1-5-21-4-5-6-1001'
GROUP = DOMAIN + '-1002'
COMPUTER = DOMAIN + '-1003'


@pytest.fixture
def facts():
    return Facts(
        types={TARGET: 'Group', ENTRY: 'User', OTHER: 'User', GROUP: 'Group', COMPUTER: 'Computer'},
        enabled={ENTRY: True, OTHER: True, COMPUTER: True},
        domain_sid={TARGET: DOMAIN}, haslaps={}, names={},
        member_of={OTHER: (GROUP,), GROUP: (TARGET,), COMPUTER: (TARGET,)},
        rights=(), admin_to=(), sessions=(),
    )


def test_nested_cross_domain_user_does_not_satisfy_goal(facts):
    base = V3Base(facts, ENTRY, TARGET, 2)
    assert not base.is_goal(V3State(accounts=frozenset({OTHER})))
    assert not base.is_goal(V3State(accounts=frozenset({COMPUTER})))


def test_foreign_nested_group_does_not_satisfy_goal(facts):
    foreign_group = 'S-1-5-21-4-5-6-2000'
    changed = replace(facts, types={**facts.types, foreign_group: 'Group'},
                      member_of={ENTRY: (foreign_group,), foreign_group: (TARGET,)})
    assert not V3Base(changed, ENTRY, TARGET, 2).is_goal(V3State(accounts=frozenset({ENTRY})))


@pytest.mark.parametrize('enabled', [False, None, 1, 'true'])
def test_only_boolean_true_enables_account(facts, enabled):
    changed = replace(facts, enabled={**facts.enabled, OTHER: enabled})
    base = V3Base(changed, ENTRY, TARGET, 2)
    assert not base.is_goal(V3State(accounts=frozenset({OTHER})))
    assert entry_problem(changed, OTHER) == 'entry_disabled'


def test_added_membership_counts_after_success(facts):
    base = V3Base(facts, ENTRY, TARGET, 1)
    before = base.initial_state()
    after = replace(before, members_added=frozenset({(ENTRY, TARGET)}), remaining_steps=0)
    assert not base.is_goal(before)
    assert base.is_goal(after)


def test_invalid_targets_are_rejected(facts):
    assert target_problem(facts, 'NOT-A-SID-512') == 'not_in_graph'
    invalid = replace(facts, domain_sid={TARGET: 'S-1-5-21-9-9-9'})
    assert target_problem(invalid, TARGET) == 'domain_sid_mismatch'
