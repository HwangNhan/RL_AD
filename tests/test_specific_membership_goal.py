"""Tests for specific principal membership goal validation."""
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv


def _setup_membership_goal_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    G.add_node("U_TARGET_MEMBER", type="User", name="U_TARGET_MEMBER@AD")
    G.add_node("U_ALREADY_MEMBER", type="User", name="U_ALREADY_MEMBER@AD")
    G.add_node("G_PARENT", type="Group", name="G_PARENT@AD")
    G.add_node("G_NESTED", type="Group", name="G_NESTED@AD")
    G.add_node("G_TARGET", type="Group", name="G_TARGET@AD")

    # U_ALREADY_MEMBER is already member of G_TARGET
    G.add_edge("U_ALREADY_MEMBER", "G_TARGET", relation="MemberOf")

    # G_NESTED is member of G_TARGET
    G.add_edge("G_NESTED", "G_TARGET", relation="MemberOf")

    return G


def test_membership_goal_does_not_trigger_from_other_controlled_user():
    G = _setup_membership_goal_graph()
    actions = {
        "dummy": {"id": "dummy", "type": "CONTROL_OBJECT", "source": "U_TARGET_MEMBER", "target": "U_ALREADY_MEMBER", "capability": "GenericAll"}
    }

    # Goal is U_TARGET_MEMBER reaching G_TARGET
    env = AttackPathEnv(
        G, actions,
        entry_node="U_TARGET_MEMBER",
        target_node="G_TARGET",
        max_steps=10,
        goal_mode="MEMBERSHIP_REACHED"
    )

    # State controlling both U_TARGET_MEMBER and U_ALREADY_MEMBER
    state_both = ADState(
        controlled_principals=frozenset({"U_TARGET_MEMBER", "U_ALREADY_MEMBER"}),
        added_memberships=frozenset(),
        remaining_steps=10
    )

    # U_TARGET_MEMBER is NOT yet in G_TARGET, so goal must be FALSE
    assert env.is_goal(state_both) is False

    # Now add U_TARGET_MEMBER to G_TARGET dynamically
    state_reached = ADState(
        controlled_principals=frozenset({"U_TARGET_MEMBER", "U_ALREADY_MEMBER"}),
        added_memberships=frozenset({("U_TARGET_MEMBER", "G_TARGET")}),
        remaining_steps=9
    )
    assert env.is_goal(state_reached) is True


def test_membership_goal_direct_vs_effective_mode():
    G = _setup_membership_goal_graph()
    actions = {}

    # 1. Direct mode requires direct edge or direct added_membership
    env_direct = AttackPathEnv(
        G, actions,
        entry_node="U_TARGET_MEMBER",
        target_node="G_TARGET",
        max_steps=10,
        goal_mode="MEMBERSHIP_REACHED",
        goal_spec={"member_sid": "U_TARGET_MEMBER", "group_sid": "G_TARGET", "membership_mode": "direct"}
    )

    # Added to G_NESTED (which is a member of G_TARGET)
    state_nested = ADState(
        controlled_principals=frozenset({"U_TARGET_MEMBER"}),
        added_memberships=frozenset({("U_TARGET_MEMBER", "G_NESTED")}),
        remaining_steps=9
    )
    # In direct mode, nested membership does NOT satisfy goal
    assert env_direct.is_goal(state_nested) is False

    # 2. Effective mode allows nested membership
    env_effective = AttackPathEnv(
        G, actions,
        entry_node="U_TARGET_MEMBER",
        target_node="G_TARGET",
        max_steps=10,
        goal_mode="MEMBERSHIP_REACHED",
        goal_spec={"member_sid": "U_TARGET_MEMBER", "group_sid": "G_TARGET", "membership_mode": "effective"}
    )
    assert env_effective.is_goal(state_nested) is True
