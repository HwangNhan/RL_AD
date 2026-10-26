"""Tests for AddMember actor-isolated permissions and self-add validation."""
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.actions.action_model import build_action_candidates
from rladpath.actions.evidence import action_evidence


def _setup_actor_isolation_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    # U1 is in G_PARENT. G_PARENT has AddMember on G_TARGET.
    # U2 is NOT in G_PARENT.
    G.add_node("U1", type="User", name="U1@AD", enabled=True, domain_sid="DOM")
    G.add_node("U2", type="User", name="U2@AD", enabled=True, domain_sid="DOM")
    G.add_node("U_DIRECT", type="User", name="U_DIRECT@AD", enabled=True, domain_sid="DOM")
    G.add_node("U_NESTED", type="User", name="U_NESTED@AD", enabled=True, domain_sid="DOM")

    G.add_node("G_SUB", type="Group", name="G_SUB@AD", domain_sid="DOM")
    G.add_node("G_PARENT", type="Group", name="G_PARENT@AD", domain_sid="DOM")
    G.add_node("G_TARGET", type="Group", name="G_TARGET@AD", domain_sid="DOM")
    G.add_node("DOM", type="Domain", name="DOM")

    # U1 -> G_PARENT
    G.add_edge("U1", "G_PARENT", relation="MemberOf")

    # U_NESTED -> G_SUB -> G_PARENT
    G.add_edge("U_NESTED", "G_SUB", relation="MemberOf")
    G.add_edge("G_SUB", "G_PARENT", relation="MemberOf")

    # G_PARENT has AddMember on G_TARGET
    G.add_edge("G_PARENT", "G_TARGET", relation="ACLCapability", rights="AddMember")

    # U_DIRECT directly has AddMember on G_TARGET
    G.add_edge("U_DIRECT", "G_TARGET", relation="ACLCapability", rights="AddMember")

    return G


def test_addmember_isolates_rights_when_two_users_controlled():
    G = _setup_actor_isolation_graph()
    actions = build_action_candidates(G)

    # Actions for U1 adding itself to G_TARGET via G_PARENT
    u1_acts = [
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U1" and a["target"] == "G_TARGET"
    ]
    assert len(u1_acts) == 1
    u1_act = u1_acts[0]

    # Actions for U2 adding itself to G_TARGET via G_PARENT
    u2_acts = [
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U2" and a["target"] == "G_TARGET"
    ]
    assert len(u2_acts) == 1
    u2_act = u2_acts[0]

    env = AttackPathEnv(
        G, actions,
        entry_node="U1", target_node="G_TARGET",
        max_steps=10, goal_mode="MEMBERSHIP_REACHED"
    )

    # State controlling BOTH U1 and U2
    state_both = ADState(
        controlled_principals=frozenset({"U1", "U2"}),
        added_memberships=frozenset(),
        remaining_steps=10
    )

    available = env.get_available_actions(state_both)

    # U1 has rights via G_PARENT -> MUST BE AVAILABLE
    assert u1_act["id"] in available

    # U2 DOES NOT have rights to G_TARGET -> MUST BE BLOCKED even though U1 is controlled!
    assert u2_act["id"] not in available


def test_addmember_actor_effective_privileges_helper():
    G = _setup_actor_isolation_graph()
    actions = build_action_candidates(G)
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="G_TARGET", max_steps=10)

    state = ADState(
        controlled_principals=frozenset({"U1", "U2"}),
        added_memberships=frozenset(),
        remaining_steps=10
    )

    assert hasattr(env, "get_actor_effective_privileges"), "AttackPathEnv must provide get_actor_effective_privileges"
    u1_privs = env.get_actor_effective_privileges("U1", state)
    u2_privs = env.get_actor_effective_privileges("U2", state)

    assert "G_PARENT" in u1_privs
    assert "G_PARENT" not in u2_privs


def test_addmember_rejects_mismatched_actor_and_member():
    G = _setup_actor_isolation_graph()
    actions = {
        "mismatched_act": {
            "id": "mismatched_act",
            "type": "ADD_MEMBER",
            "source": "U1",
            "target": "G_TARGET",
            "capability": "AddMember",
            "actor": "U1",
            "member": "U2",  # Not self-add!
            "permission_holder": "G_PARENT"
        }
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="G_TARGET", max_steps=10)
    state = ADState(controlled_principals=frozenset({"U1"}), remaining_steps=10)

    available = env.get_available_actions(state)
    assert "mismatched_act" not in available


def test_addmember_supports_privilege_acquired_via_dynamic_membership_in_prior_step():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    G.add_node("U_DYNAMIC", type="User", name="U_DYNAMIC@AD", enabled=True, domain_sid="DOM")
    G.add_node("G_STEP1", type="Group", name="G_STEP1@AD", domain_sid="DOM")
    G.add_node("G_TARGET_FINAL", type="Group", name="G_TARGET_FINAL@AD", domain_sid="DOM")
    G.add_node("DOM", type="Domain", name="DOM")

    # G_STEP1 has AddMember on G_TARGET_FINAL
    G.add_edge("G_STEP1", "G_TARGET_FINAL", relation="ACLCapability", rights="AddMember")

    actions = build_action_candidates(G)
    act_step2 = next(
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U_DYNAMIC" and a["target"] == "G_TARGET_FINAL"
    )

    env = AttackPathEnv(G, actions, entry_node="U_DYNAMIC", target_node="G_TARGET_FINAL", max_steps=10)

    # Initial state: U_DYNAMIC is NOT in G_STEP1 -> action not available
    s0 = env.initial_state()
    assert act_step2["id"] not in env.get_available_actions(s0)

    # State after step 1: U_DYNAMIC has been added to G_STEP1!
    s1 = ADState(
        controlled_principals=frozenset({"U_DYNAMIC"}),
        added_memberships=frozenset({("U_DYNAMIC", "G_STEP1")}),
        remaining_steps=9
    )
    # Now act_step2 MUST be available!
    assert act_step2["id"] in env.get_available_actions(s1)


def test_graph_immutability_and_reset_clears_added_memberships():
    G = _setup_actor_isolation_graph()
    actions = build_action_candidates(G)
    u1_act = next(
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U1" and a["target"] == "G_TARGET"
    )

    env = AttackPathEnv(G, actions, entry_node="U1", target_node="G_TARGET", max_steps=10)
    s0, _ = env.reset()
    assert len(s0.added_memberships) == 0

    s1, _, _, _, _ = env.step(u1_act["id"])
    assert ("U1", "G_TARGET") in s1.added_memberships
    # Underlying NetworkX graph MUST NOT be mutated!
    assert not G.has_edge("U1", "G_TARGET")

    # Reset must clear added_memberships
    s_reset, _ = env.reset()
    assert len(s_reset.added_memberships) == 0
    assert ("U1", "G_TARGET") not in s_reset.added_memberships
