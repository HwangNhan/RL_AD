"""Small, hand-specified transition cases for the v3 model."""

import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.model import V3Base


DOMAIN = 'S-1-5-21-1-2-3'
ENTRY = DOMAIN + '-1000'
GROUP = DOMAIN + '-1001'
TARGET = DOMAIN + '-512'
HOST = DOMAIN + '-1002'
USER = DOMAIN + '-1003'


def make_base(*, rights=(), admin_to=(), sessions=(), members=None, steps=4):
    facts = Facts(
        types={ENTRY: 'User', GROUP: 'Group', TARGET: 'Group', HOST: 'Computer', USER: 'User'},
        enabled={ENTRY: True, HOST: True, USER: True}, domain_sid={TARGET: DOMAIN},
        haslaps={HOST: True}, names={},
        member_of={GROUP: (TARGET,), USER: (TARGET,)} if members is None else members,
        rights=rights, admin_to=admin_to, sessions=sessions,
    )
    return V3Base(facts, ENTRY, TARGET, steps, sliced=False)


def find(base, state, kind, target):
    return [a for a in base.get_available_actions(state)
            if base.actions_dict[a]['type'] == kind and base.actions_dict[a]['target'] == target]


@pytest.mark.parametrize(('right', 'chain'), [
    ('GenericAll', ('ADD_MEMBER',)),
    ('GenericWrite', ('ADD_MEMBER',)),
    ('AddSelf', ('ADD_MEMBER',)),
    ('WriteDacl', ('GRANT_RIGHT', 'ADD_MEMBER')),
    ('Owns', ('GRANT_RIGHT', 'ADD_MEMBER')),
    ('WriteOwner', ('TAKE_OWNERSHIP', 'GRANT_RIGHT', 'ADD_MEMBER')),
])
def test_group_right_requires_each_successful_transition(right, chain):
    base = make_base(rights=((ENTRY, right, GROUP),))
    state = base.initial_state()
    for kind in chain:
        assert not base.is_goal(state)
        actions = find(base, state, kind, GROUP)
        assert len(actions) == 1
        state = base.successor(state, actions[0])
    assert base.is_goal(state)


def test_session_requires_local_admin_not_key_credential_control():
    base = make_base(rights=((ENTRY, 'AddKeyCredentialLink', HOST),), sessions=((HOST, USER),))
    state = base.initial_state()
    state = base.successor(state, find(base, state, 'KEY_CREDENTIAL_ACCESS', HOST)[0])
    assert not find(base, state, 'SESSION_CREDENTIAL_ACCESS', USER)
    assert not base.is_goal(state)


def test_session_available_after_admin_access():
    base = make_base(admin_to=((ENTRY, HOST),), sessions=((HOST, USER),))
    state = base.initial_state()
    assert not find(base, state, 'SESSION_CREDENTIAL_ACCESS', USER)
    state = base.successor(state, find(base, state, 'ADMIN_ACCESS', HOST)[0])
    state = base.successor(state, find(base, state, 'SESSION_CREDENTIAL_ACCESS', USER)[0])
    assert base.is_goal(state)


def test_group_right_is_not_usable_without_membership():
    base = make_base(rights=((GROUP, 'GenericAll', TARGET),), members={})
    assert not find(base, base.initial_state(), 'ADD_MEMBER', TARGET)
