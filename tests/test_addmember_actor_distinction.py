"""Tests for AddMember distinguishing actor, member, permission_holder, and target_group."""
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.actions.action_model import build_action_candidates
from rladpath.actions.evidence import action_evidence


def _setup_inherited_addmember_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    # Nodes
    G.add_node("U_DIRECT", type="User", name="U_DIRECT@AD", domain_sid="DOM", enabled=True)
    G.add_node("U_INHERITED", type="User", name="U_INHERITED@AD", domain_sid="DOM", enabled=True)
    G.add_node("U_NO_RIGHT", type="User", name="U_NO_RIGHT@AD", domain_sid="DOM", enabled=True)
    G.add_node("G_SUB", type="Group", name="G_SUB@AD", domain_sid="DOM")
    G.add_node("G_PARENT", type="Group", name="G_PARENT@AD", domain_sid="DOM")
    G.add_node("G_TARGET_A", type="Group", name="G_TARGET_A@AD", domain_sid="DOM")
    G.add_node("G_TARGET_B", type="Group", name="G_TARGET_B@AD", domain_sid="DOM")
    G.add_node("DOM", type="Domain", name="DOM")

    # U_DIRECT directly has AddMember on G_TARGET_A
    G.add_edge("U_DIRECT", "G_TARGET_A", relation="ACLCapability", rights="AddMember")

    # U_INHERITED -> G_SUB -> G_PARENT
    G.add_edge("U_INHERITED", "G_SUB", relation="MemberOf")
    G.add_edge("G_SUB", "G_PARENT", relation="MemberOf")

    # G_PARENT has AddMember on G_TARGET_B
    G.add_edge("G_PARENT", "G_TARGET_B", relation="ACLCapability", rights="AddMember")

    return G


def test_addmember_actor_distinction_and_inherited_permission():
    G = _setup_inherited_addmember_graph()
    actions = build_action_candidates(G)

    # Find the action where U_INHERITED adds itself to G_TARGET_B via G_PARENT
    inherited_acts = [
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U_INHERITED" and a["target"] == "G_TARGET_B"
    ]
    assert len(inherited_acts) == 1
    act = inherited_acts[0]
    assert act["permission_holder"] == "G_PARENT"
    assert act["member"] == "U_INHERITED"
    assert act["actor"] == "U_INHERITED"

    # In environment, state controlling U_INHERITED can execute this
    env = AttackPathEnv(G, actions, entry_node="U_INHERITED", target_node="G_TARGET_B", max_steps=10, goal_mode="MEMBERSHIP_REACHED")
    init_state = env.initial_state()

    available = env.get_available_actions(init_state)
    assert act["id"] in available

    # Transition
    next_state, reward, term, trunc, info = env.transition(init_state, act["id"], 0)
    assert info["valid_action"] is True
    assert ("U_INHERITED", "G_TARGET_B") in next_state.added_memberships
    # Crucial: G_PARENT is NOT added to added_memberships as a member
    assert ("G_PARENT", "G_TARGET_B") not in next_state.added_memberships
    # Crucial: G_TARGET_B is NOT in controlled_principals
    assert "G_TARGET_B" not in next_state.controlled_principals

    # Check graph immutability
    assert not G.has_edge("U_INHERITED", "G_TARGET_B")


def test_addmember_blocks_unauthorized_user():
    G = _setup_inherited_addmember_graph()
    actions = build_action_candidates(G)

    # U_NO_RIGHT does not belong to G_PARENT or have direct ACE
    unauth_acts = [
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U_NO_RIGHT"
    ]
    # Even if candidates exist, none must be available when controlling only U_NO_RIGHT
    env = AttackPathEnv(G, actions, entry_node="U_NO_RIGHT", target_node="G_TARGET_B", max_steps=10, goal_mode="MEMBERSHIP_REACHED")
    init_state = env.initial_state()
    available = env.get_available_actions(init_state)
    for a in unauth_acts:
        assert a["id"] not in available


def test_addmember_evidence_witness_path():
    G = _setup_inherited_addmember_graph()
    actions = build_action_candidates(G)
    inherited_act = next(
        a for a in actions.values()
        if a["type"] == "ADD_MEMBER" and a.get("actor") == "U_INHERITED" and a["target"] == "G_TARGET_B"
    )

    ev = action_evidence(G, inherited_act, state={"U_INHERITED"})
    assert ev["action_type"] == "ADD_MEMBER"
    assert "membership_witness" in ev
    # Witness should show U_INHERITED -> G_SUB -> G_PARENT
    witness_nodes = [w["source"] for w in ev["membership_witness"]] + [ev["membership_witness"][-1]["target"]]
    assert witness_nodes == ["U_INHERITED", "G_SUB", "G_PARENT"]
