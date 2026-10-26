"""Tests for robust Q-table serialization, deserialization, and schema validation."""
from pathlib import Path
import json
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.pipeline import save_json


def test_adstate_canonical_roundtrip_includes_remaining_steps():
    state = ADState(
        controlled_principals=frozenset({"USER1", "USER2"}),
        added_memberships=frozenset({("USER1", "GROUP1")}),
        obtained_tickets=frozenset({"SVC_ACCOUNT"}),
        remaining_steps=7
    )
    canonical = state.to_canonical()
    assert canonical["state_schema_version"] == 1
    assert canonical["controlled_principals"] == ["USER1", "USER2"]
    assert canonical["added_memberships"] == [("USER1", "GROUP1")]
    assert canonical["obtained_tickets"] == ["SVC_ACCOUNT"]
    assert canonical["remaining_steps"] == 7

    restored = ADState.from_canonical(canonical)
    assert restored == state
    assert restored.remaining_steps == 7


def test_adstate_from_canonical_rejects_missing_or_invalid_remaining_steps():
    incomplete = {
        "state_schema_version": 1,
        "controlled_principals": ["USER1"],
        "added_memberships": [],
        "obtained_tickets": [],
        # missing remaining_steps
    }
    with pytest.raises(ValueError, match="remaining_steps"):
        ADState.from_canonical(incomplete)

    invalid_steps = {
        "state_schema_version": 1,
        "controlled_principals": ["USER1"],
        "added_memberships": [],
        "obtained_tickets": [],
        "remaining_steps": -5
    }
    with pytest.raises(ValueError, match="remaining_steps"):
        ADState.from_canonical(invalid_steps)


def test_adstate_from_canonical_rejects_missing_or_bad_schema_version():
    bad_schema = {
        "controlled_principals": ["USER1"],
        "added_memberships": [],
        "obtained_tickets": [],
        "remaining_steps": 10
    }
    with pytest.raises(ValueError, match="state_schema_version"):
        ADState.from_canonical(bad_schema)


def test_pipeline_qtable_roundtrip_with_non_100_max_steps(tmp_path):
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    G.add_node("U1", type="User", name="U1")
    G.add_node("U2", type="User", name="U2")
    G.add_node("T", type="Computer", name="T")
    G.add_edge("U1", "U2", relation="ACLCapability", rights="GenericAll")
    G.add_edge("U2", "T", relation="AdminTo")

    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"},
        "act2": {"id": "act2", "type": "ADMIN_ACCESS", "source": "U2", "target": "T", "capability": "AdminTo"}
    }

    env = AttackPathEnv(G, actions, entry_node="U1", target_node="T", max_steps=10, goal_mode="OBJECT_CONTROL")
    agent = QLearningAgent(env, seed=42)
    agent.train(30)

    # Must have entries with remaining_steps != 100
    assert any(isinstance(state, ADState) and state.remaining_steps < 10 for (state, _) in agent.q_table)

    # Save using pipeline-format dictionary
    out_file = tmp_path / "q_table.json"
    metadata = {
        "dataset_id": "SYNTHETIC_TEST",
        "scenario_id": "test_scenario",
        "seed": 42,
        "reward_profile": "R1",
        "goal_mode": "OBJECT_CONTROL",
        "action_catalog_version": "v1",
        "max_steps": 10,
        "dataset_checksums": {},
        "reward_configuration_version": "R1"
    }

    q_table_data = {
        "training_metadata": metadata,
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {"state": state.to_canonical() if isinstance(state, ADState) else sorted(state), "action_id": aid, "value": val}
            for (state, aid), val in sorted(agent.q_table.items(), key=lambda item: (sorted(item[0][0]) if not isinstance(item[0][0], ADState) else item[0][0].canonical_sort_key(), item[0][1]))
        ]
    }
    out_file.write_text(json.dumps(q_table_data, indent=2))

    # Read back and verify exact state match and Q-value lookup
    loaded = json.loads(out_file.read_text())
    restored_table = {}
    for row in loaded["entries"]:
        assert isinstance(row["state"], dict)
        st = ADState.from_canonical(row["state"])
        assert st.remaining_steps in (10, 9, 8)
        restored_table[(st, row["action_id"])] = row["value"]

    for key, val in agent.q_table.items():
        assert key in restored_table
        assert restored_table[key] == val
