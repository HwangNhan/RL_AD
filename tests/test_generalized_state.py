"""Tests for standardized multi-dimensional ADState."""
import pytest
from rladpath.domain.state import ADState


def test_ad_state_creation_and_defaults():
    state = ADState(
        controlled_principals=frozenset({"USER_SID_1"}),
        added_memberships=frozenset(),
        obtained_tickets=frozenset(),
        remaining_steps=100,
    )
    assert state.controlled_principals == frozenset({"USER_SID_1"})
    assert state.added_memberships == frozenset()
    assert state.obtained_tickets == frozenset()
    assert state.remaining_steps == 100
    assert state.controlled_nodes == frozenset({"USER_SID_1"})


def test_ad_state_is_hashable_and_deterministic():
    s1 = ADState(
        controlled_principals=frozenset(["B", "A"]),
        added_memberships=frozenset([("A", "G1")]),
        obtained_tickets=frozenset(["SVC1"]),
        remaining_steps=50,
    )
    s2 = ADState(
        controlled_principals=frozenset(["A", "B"]),
        added_memberships=frozenset([("A", "G1")]),
        obtained_tickets=frozenset(["SVC1"]),
        remaining_steps=50,
    )
    assert s1 == s2
    assert hash(s1) == hash(s2)
    q_table = {s1: 42.0}
    assert q_table[s2] == 42.0


def test_ad_state_canonical_serialization():
    s = ADState(
        controlled_principals=frozenset(["USER_2", "USER_1"]),
        added_memberships=frozenset([("USER_1", "GROUP_A")]),
        obtained_tickets=frozenset(["SVC_SQL"]),
        remaining_steps=10,
    )
    canonical = s.to_canonical()
    assert canonical["controlled_principals"] == ["USER_1", "USER_2"]
    assert canonical["added_memberships"] == [("USER_1", "GROUP_A")]
    assert canonical["obtained_tickets"] == ["SVC_SQL"]
    assert canonical["remaining_steps"] == 10

    reconstructed = ADState.from_canonical(canonical)
    assert reconstructed == s


def test_ad_state_iteration_and_string_representation():
    s = ADState(
        controlled_principals=frozenset(["USER_1"]),
        added_memberships=frozenset([("USER_1", "GROUP_A")]),
        obtained_tickets=frozenset(["SVC_SQL"]),
        remaining_steps=10,
    )
    items = sorted(list(s))
    assert "USER_1" in items
    assert "member:USER_1:GROUP_A" in items
    assert "ticket:SVC_SQL" in items
