"""Unit and integration tests for generalized AD snapshot intake."""
from pathlib import Path
import pytest
from rladpath.data.integrity import compute_sha256
from rladpath.data.snapshot_importer import import_snapshot, verify_snapshot
from rladpath.data.snapshot_manifest import validate_snapshot_manifest
from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates


def test_generalized_intake_standalone_zip(tmp_path):
    root = Path(__file__).resolve().parents[1]
    source_zip = root / "datasets/A1/E1_ENTERPRISE_MAIN/source/20261016011739_BloodHound.zip"
    assert source_zip.exists()
    dest = tmp_path / "standalone_intake"

    manifest = import_snapshot(source_zip, dest, stage="AD_SNAPSHOT", snapshot_role="standalone")

    assert manifest["stage"] == "AD_SNAPSHOT"
    assert manifest["snapshot_role"] == "standalone"
    assert manifest["dataset_id"].startswith("AD_SNAPSHOT_STANDALONE_")
    assert manifest["collection"]["collector_host"] == "unknown"
    assert manifest["collection"]["collection_methods"] == ["unknown"]
    assert manifest["collection"]["completeness"] == "pending_review"

    # Byte preservation
    assert (dest / "source" / source_zip.name).read_bytes() == source_zip.read_bytes()
    assert compute_sha256(dest / "source" / source_zip.name) == manifest["integrity"]["source_zip_sha256"]

    # Read-only verification
    verified = verify_snapshot(dest)
    assert verified["dataset_id"] == manifest["dataset_id"]

    # Graph and action candidates generation
    data = load_dataset(dest / "json", dest / "manifest.yaml")
    graph = build_multigraph(data, action_model_version="a3-capabilities-v2")
    actions = build_action_candidates(graph)

    assert graph.number_of_nodes() == 339
    assert len(actions) == 739
