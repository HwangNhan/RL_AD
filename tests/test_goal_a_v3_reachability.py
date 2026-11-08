"""Distances and fixed-point reachability are distinct, with explicit limits."""

import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.model import SpaceExplosion, V3Base
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance, structural_closure


DOMAIN = 'S-1-5-21-1-2-3'
ENTRY, ADMIN, TARGET = DOMAIN + '-1000', DOMAIN + '-1001', DOMAIN + '-512'


def world(rights):
    facts = Facts(types={ENTRY: 'User', ADMIN: 'User', TARGET: 'Group'},
                  enabled={ENTRY: True, ADMIN: True}, domain_sid={TARGET: DOMAIN},
                  haslaps={}, names={}, member_of={ADMIN: (TARGET,)}, rights=rights,
                  admin_to=(), sessions=())
    return V3Base(facts, ENTRY, TARGET, 1, sliced=False)


def test_bounded_no_path_but_structural_path():
    base = world(((ENTRY, 'WriteDacl', ADMIN),))
    assert bounded_shortest_distance(base, 1)[0] is None
    assert bounded_shortest_distance(base, 2)[0] == 2
    result = structural_closure(base)
    assert result.reachable
    assert len(result.witness_actions) == result.effects_added == 2


def test_structurally_unreachable_at_fixed_point():
    base = world(())
    result = structural_closure(base)
    assert not result.reachable
    assert result.effects_added == 0
    assert result.legal_action_scans == 1


def test_limits_raise_instead_of_claiming_unreachable():
    base = world(((ENTRY, 'GenericAll', ADMIN),))
    with pytest.raises(SpaceExplosion):
        bounded_shortest_distance(base, 2, max_states=1)
    with pytest.raises(SpaceExplosion):
        structural_closure(base, max_effects=0)
