import hashlib
from pathlib import Path

import yaml

from scripts.preflight_proposal_aligned_path_benchmark import dataset_mapping, tradeoff_witness


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evaluation/proposal_aligned_path_benchmark_v1.yaml"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_preflight_split_is_locked_and_holdout_is_sealed():
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "draft_preflight"
    assert config["test_opened"] is False
    assert config["splits"]["train"]["dataset_id"] == "UP_efa823a54f6f4e44"
    assert config["splits"]["development"]["dataset_id"] == "UP_8124cd85d630496b"
    assert config["splits"]["development"]["may_update_official_q_table"] is False
    assert config["splits"]["holdout"] == {
        "dataset_id": "UP_27664bdaa11547c5",
        "adsynth_seed": 2026102411,
        "sealed": True,
        "opened": False,
        "may_update_official_q_table": False,
    }
    assert config["guards"]["train_on_a3"] is False
    assert config["guards"]["holdout_graph_may_be_loaded_during_preflight"] is False


def test_canonical_raw_hashes_and_registration_mappings_match():
    expected = {
        "UP_efa823a54f6f4e44": (
            "datasets/2026-10-23_14-13-33-683.json",
            "1ee87de97772a90e6cde2c97d959ea90d397af5522090e04e59f68753adeaccb",
        ),
        "UP_8124cd85d630496b": (
            "datasets/2026-10-23_14-14-25-886.json",
            "041641348b41d5effe2ba262f7bf028f77795f1227f74120b7c08fce67187b50",
        ),
    }
    for dataset_id, (raw, digest) in expected.items():
        assert sha256(ROOT / raw) == digest
        mapping = dataset_mapping(dataset_id)
        assert mapping["raw_sha256"] == digest
        assert mapping["registered_dataset_id"] == dataset_id
        assert mapping["converter_version"] == "2.2.0"
        assert mapping["reload_equivalent"] is True
        assert mapping["provenance"]["source_type"] == "synthetic_adsynth"
        assert mapping["provenance"]["empirical"] is False


def test_tradeoff_requires_short_high_detection_and_longer_better_route():
    metrics = [
        {"path_index": 0, "path_length": 2, "detection_probability": 0.70,
         "expected_value_score": 50.0},
        {"path_index": 1, "path_length": 3, "detection_probability": 0.40,
         "expected_value_score": 48.0},
    ]
    witness = tradeoff_witness(metrics, high_threshold=0.50, improvement=0.05)
    assert witness["short_path_index"] == 0
    assert witness["long_path_index"] == 1
    assert witness["longer_route_is_stealthier"] is True
    assert tradeoff_witness(metrics, high_threshold=0.80, improvement=0.05) is None
