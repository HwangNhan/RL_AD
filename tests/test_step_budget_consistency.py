"""Tests for step budget consistency and boundary conditions in ADState and AttackPathEnv."""
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv


def _setup_budget_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    G.add_node("U1", type="User", name="U1@AD")
    G.add_node("U2", type="User", name="U2@AD")
    G.add_node("U3", type="User", name="U3@AD")
    G.add_edge("U1", "U2", relation="ACLCapability", rights="GenericAll")
    G.add_edge("U2", "U3", relation="ACLCapability", rights="GenericAll")
    return G


def test_step_budget_invariant_and_mismatch_detection():
    G = _setup_budget_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"},
        "act2": {"id": "act2", "type": "CONTROL_OBJECT", "source": "U2", "target": "U3", "capability": "GenericAll"},
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U3", max_steps=5, goal_mode="OBJECT_CONTROL")
    init_state = env.initial_state()
    assert init_state.remaining_steps == 5

    # Passing mismatched step_count (e.g. step_count=2 when remaining_steps=5) must fail
    with pytest.raises(ValueError, match="remaining_steps"):
        env.transition(init_state, "act1", step_count=2)

    # Valid step
    s1, r1, term1, trunc1, info1 = env.transition(init_state, "act1", step_count=0)
    assert s1.remaining_steps == 4
    assert info1["step_count"] == 1


def test_invalid_action_consumes_step_budget():
    G = _setup_budget_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"},
        "act2": {"id": "act2", "type": "CONTROL_OBJECT", "source": "U2", "target": "U3", "capability": "GenericAll"},
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U3", max_steps=5, goal_mode="OBJECT_CONTROL")
    init_state = env.initial_state()

    # act2 is not available from U1
    s_inv, r_inv, term_inv, trunc_inv, info_inv = env.transition(init_state, "act2", step_count=0)
    assert info_inv["valid_action"] is False
    assert s_inv.remaining_steps == 4  # budget still decremented!


def test_goal_reached_at_exact_last_step_is_success():
    G = _setup_budget_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"},
        "act2": {"id": "act2", "type": "CONTROL_OBJECT", "source": "U2", "target": "U3", "capability": "GenericAll"},
    }
    # Exactly 2 steps allowed
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U3", max_steps=2, goal_mode="OBJECT_CONTROL")
    s0 = env.initial_state()
    assert s0.remaining_steps == 2

    s1, _, term1, trunc1, _ = env.transition(s0, "act1", 0)
    assert s1.remaining_steps == 1
    assert term1 is False and trunc1 is False

    s2, _, term2, trunc2, info2 = env.transition(s1, "act2", 1)
    assert s2.remaining_steps == 0
    # Must be goal success, NOT max_steps truncation!
    assert info2["reached_target"] is True
    assert term2 is True
    assert trunc2 is False
    assert info2["termination_reason"] == "goal"


def test_transition_with_zero_remaining_steps_is_rejected():
    G = _setup_budget_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"},
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U3", max_steps=1, goal_mode="OBJECT_CONTROL")
    s_zero = ADState(controlled_principals=frozenset({"U1"}), remaining_steps=0)

    with pytest.raises(ValueError, match="completed episode"):
        env.transition(s_zero, "act1", step_count=1)
