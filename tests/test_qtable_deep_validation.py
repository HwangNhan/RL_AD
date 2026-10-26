"""Tests for deep Q-table validation: schema, graph semantics, budget bounds, and context matching."""
from pathlib import Path
import json
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent


def _setup_synthetic_multibranch_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    # S -> A (branch 1) -> T
    # S -> B (branch 2) -> T
    G.add_node("S", type="User", name="S@AD", enabled=True, domain_sid="DOM")
    G.add_node("A", type="User", name="A@AD", enabled=True, domain_sid="DOM")
    G.add_node("B", type="User", name="B@AD", enabled=True, domain_sid="DOM")
    G.add_node("T", type="Computer", name="T@AD", domain_sid="DOM")
    G.add_node("G_ADMINS", type="Group", name="G_ADMINS@AD", domain_sid="DOM")
    G.add_node("DOM", type="Domain", name="DOM")

    G.add_edge("S", "A", relation="ACLCapability", rights="GenericAll")
    G.add_edge("S", "B", relation="ACLCapability", rights="GenericAll")
    G.add_edge("A", "T", relation="AdminTo")
    G.add_edge("B", "T", relation="AdminTo")
    return G


def _base_metadata(max_steps=10):
    return {
        "schema_version": 1,
        "dataset_id": "SYNTHETIC_DATA",
        "scenario_id": "test_scenario",
        "seed": 42,
        "reward_profile": "R1",
        "goal_mode": "OBJECT_CONTROL",
        "goal_spec": {"goal_mode": "OBJECT_CONTROL", "target": "T"},
        "entry_node": "S", "target_node": "T", "model_context_version": 1,
        "gamma": .9,
        "rewards": {"goal": 100, "step": -1, "dead_end": -10, "invalid_action": -5},
        "action_catalog_version": "a3-capabilities-v2",
        "state_schema_version": 1,
        "max_steps": max_steps,
        "dataset_checksums": {"synthetic": "a" * 64},
        "reward_configuration_version": "R1-v1"
    }


def test_qtable_rejects_remaining_steps_exceeding_max_steps(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    model_data = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 999  # > max_steps 10!
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    model_file = tmp_path / "q_table.json"
    model_file.write_text(json.dumps(model_data))

    from rladpath.pipeline import load_q_table_model
    with pytest.raises(ValueError, match="remaining_steps"):
        load_q_table_model(model_file, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_remaining_steps_boolean_or_negative(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    from rladpath.pipeline import load_q_table_model

    # Boolean remaining_steps
    data_bool = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": True
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    f_bool = tmp_path / "q_bool.json"
    f_bool.write_text(json.dumps(data_bool))
    with pytest.raises(ValueError, match="remaining_steps"):
        load_q_table_model(f_bool, env, actions, _base_metadata(max_steps=10))

    # Negative remaining_steps
    data_neg = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": -1
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    f_neg = tmp_path / "q_neg.json"
    f_neg.write_text(json.dumps(data_neg))
    with pytest.raises(ValueError, match="remaining_steps"):
        load_q_table_model(f_neg, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_state_with_nonexistent_sid(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    model_data = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S", "NONEXISTENT_SID"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 9
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    model_file = tmp_path / "q_table.json"
    model_file.write_text(json.dumps(model_data))

    from rladpath.pipeline import load_q_table_model
    with pytest.raises(ValueError, match="NONEXISTENT_SID|unknown|graph"):
        load_q_table_model(model_file, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_membership_target_not_group(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    # Target "A" is a User, NOT a Group!
    model_data = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [["S", "A"]],
                    "obtained_tickets": [],
                    "remaining_steps": 9
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    model_file = tmp_path / "q_table.json"
    model_file.write_text(json.dumps(model_data))

    from rladpath.pipeline import load_q_table_model
    with pytest.raises(ValueError, match="Group|membership"):
        load_q_table_model(model_file, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_duplicate_items_in_state_lists(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    model_data = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S", "S"],  # duplicate!
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 9
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    model_file = tmp_path / "q_table.json"
    model_file.write_text(json.dumps(model_data))

    from rladpath.pipeline import load_q_table_model
    with pytest.raises(ValueError, match="duplicate"):
        load_q_table_model(model_file, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_terminal_or_zero_budget_states(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    from rladpath.pipeline import load_q_table_model

    # 1. State with remaining_steps == 0 cannot take actions
    data_zero = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 0
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    f_zero = tmp_path / "q_zero.json"
    f_zero.write_text(json.dumps(data_zero))
    with pytest.raises(ValueError, match="budget|terminal|decision"):
        load_q_table_model(f_zero, env, actions, _base_metadata(max_steps=10))

    # 2. State where goal is already reached
    data_goal = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S", "T"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 5
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    f_goal = tmp_path / "q_goal.json"
    f_goal.write_text(json.dumps(data_goal))
    with pytest.raises(ValueError, match="goal|terminal"):
        load_q_table_model(f_goal, env, actions, _base_metadata(max_steps=10))


def test_qtable_rejects_non_finite_values(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "S", "target": "A", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")

    from rladpath.pipeline import load_q_table_model

    # Bool value
    data_bool = {
        "schema_version": 1,
        "training_metadata": _base_metadata(max_steps=10),
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["S"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 10
                },
                "action_id": "act1",
                "value": True
            }
        ]
    }
    f_bool = tmp_path / "q_val_bool.json"
    f_bool.write_text(json.dumps(data_bool))
    with pytest.raises(ValueError, match="value|finite"):
        load_q_table_model(f_bool, env, actions, _base_metadata(max_steps=10))


def test_production_train_save_load_roundtrip_policy_fidelity(tmp_path):
    G = _setup_synthetic_multibranch_graph()
    from rladpath.actions.action_model import build_action_candidates
    actions = build_action_candidates(G)

    env = AttackPathEnv(G, actions, entry_node="S", target_node="T", max_steps=5, goal_mode="OBJECT_CONTROL")
    agent = QLearningAgent(env, seed=42)
    agent.train(50)

    # Policy before saving
    eval_before = agent.evaluate()
    assert eval_before["success"] is True

    # Save via pipeline logic
    from rladpath.pipeline import save_q_table_model, load_q_table_model
    q_file = tmp_path / "q_table.json"
    metadata = _base_metadata(max_steps=5)
    save_q_table_model(q_file, agent.q_table, metadata)

    # Load into fresh agent
    loaded_agent = QLearningAgent(env, seed=42)
    loaded_table = load_q_table_model(q_file, env, actions, metadata)
    loaded_agent.q_table = loaded_table

    # Policy and Q-values match exactly
    eval_after = loaded_agent.evaluate()
    assert eval_after["success"] == eval_before["success"]
    assert eval_after["path_length"] == eval_before["path_length"]
    assert [a["action_id"] for a in eval_after["actions"]] == [a["action_id"] for a in eval_before["actions"]]
    assert loaded_agent.q_table == agent.q_table
