"""Tests enforcing A3 action model version policy and deprecation of v1."""
import pytest
from pathlib import Path
from rladpath.data.dataset_config import validate_config, SUPPORTED_ACTION_MODELS
from rladpath.pipeline import load_q_table_model
import networkx as nx


def test_supported_action_models_constant_defined():
    """SUPPORTED_ACTION_MODELS must be centralized and define supported models per stage."""
    assert "A1" in SUPPORTED_ACTION_MODELS
    assert "ToyGraph" in SUPPORTED_ACTION_MODELS
    assert "A3" in SUPPORTED_ACTION_MODELS
    assert "AD_SNAPSHOT" in SUPPORTED_ACTION_MODELS
    assert SUPPORTED_ACTION_MODELS["A1"] == {"a1-capabilities-v2"}
    assert SUPPORTED_ACTION_MODELS["ToyGraph"] == {"a1-capabilities-v2"}
    assert SUPPORTED_ACTION_MODELS["A3"] == {"a3-capabilities-v2"}
    assert SUPPORTED_ACTION_MODELS["AD_SNAPSHOT"] == {"a3-capabilities-v2"}


def test_reject_deprecated_a3_v1_in_dataset_config(tmp_path):
    """Active A3 pipeline config must reject a3-domain-auth-v1 with explicit deprecation message."""
    manifest_file = tmp_path / "manifest.yaml"
    manifest_file.write_text("dataset_id: a3_test\nstage: A3\n", encoding="utf-8")
    dataset_dir = tmp_path / "data"
    dataset_dir.mkdir()
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    config = {
        "dataset_id": "a3_test",
        "stage": "A3",
        "dataset_dir": dataset_dir,
        "manifest": manifest_file,
        "output_dir": out_dir,
        "action_model_version": "a3-domain-auth-v1",
    }

    with pytest.raises(ValueError, match="a3-domain-auth-v1.*deprecated"):
        validate_config(config, tmp_path)


def test_reject_unknown_action_model_version(tmp_path):
    """Unknown action model version must be rejected."""
    manifest_file = tmp_path / "manifest.yaml"
    manifest_file.write_text("dataset_id: a3_test\nstage: A3\n", encoding="utf-8")
    dataset_dir = tmp_path / "data"
    dataset_dir.mkdir()
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    config = {
        "dataset_id": "a3_test",
        "stage": "A3",
        "dataset_dir": dataset_dir,
        "manifest": manifest_file,
        "output_dir": out_dir,
        "action_model_version": "a3-unknown-v99",
    }

    with pytest.raises(ValueError, match="unsupported"):
        validate_config(config, tmp_path)


def test_accept_a3_capabilities_v2(tmp_path):
    """a3-capabilities-v2 is accepted for A3."""
    manifest_file = tmp_path / "manifest.yaml"
    manifest_file.write_text("dataset_id: a3_test\nstage: A3\n", encoding="utf-8")
    dataset_dir = tmp_path / "data"
    dataset_dir.mkdir()
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    config = {
        "dataset_id": "a3_test",
        "stage": "A3",
        "dataset_dir": dataset_dir,
        "manifest": manifest_file,
        "output_dir": out_dir,
        "action_model_version": "a3-capabilities-v2",
    }

    validated = validate_config(config, tmp_path)
    assert validated["action_model_version"] == "a3-capabilities-v2"


def test_qtable_loader_rejects_deprecated_or_mismatched_action_model(tmp_path):
    """Q-table loader must reject models with deprecated a3-domain-auth-v1 or mismatched action model."""
    import json
    from rladpath.env.attack_path_env import AttackPathEnv

    G = nx.DiGraph()
    G.add_node("U1", type="User")
    G.add_node("G1", type="Group")
    env = AttackPathEnv(G, {}, entry_node="U1", target_node="G1", max_steps=10, action_model_version="a3-capabilities-v2")

    model_path = tmp_path / "q_table.json"
    checkpoint = {
        "schema_version": 1,
        "training_metadata": {
            "algorithm": "tabular_q_learning",
            "episodes": 10,
            "max_steps": 10,
            "state_schema_version": 1,
            "action_model_version": "a3-domain-auth-v1",
            "scenario": {
                "entry_node": "U1",
                "target_node": "G1",
                "goal_spec": {"goal_mode": "NODE_REACHED", "target": "G1"},
            },
        },
        "entries": [],
    }
    model_path.write_text(json.dumps(checkpoint), encoding="utf-8")

    with pytest.raises(ValueError, match="deprecated|mismatch"):
        load_q_table_model(model_path, env, expected_action_model_version="a3-capabilities-v2")
