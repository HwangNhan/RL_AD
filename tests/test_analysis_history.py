import json

import pytest
from fastapi import HTTPException

from rladpath.analysis_history import AnalysisHistoryError, persist_result_manifest, public_record, validate_result
from rladpath.api import service


def completed_job(tmp_path):
    job = tmp_path / "analysis"
    artifacts = job / "artifacts" / "run"
    artifacts.mkdir(parents=True)
    (artifacts / "run_metadata.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    (artifacts / "analysis_report.json").write_text(json.dumps({"dataset_id": "DS", "dijkstra": {"status": "found"}}), encoding="utf-8")
    record = {"run_id": "a" * 32, "status": "completed", "artifact_dir": "artifacts/run",
              "created_at": "2026-01-01T00:00:00+00:00", "finished_at": "2026-01-01T00:00:01+00:00",
              "parameters": {"datasetId": "DS", "algorithm": "analysis", "seed": 42},
              "resolved_parameters": {"datasetId": "DS", "algorithm": "analysis", "seed": 42},
              "resolved_scenario": {"sourceId": "U", "targetId": "T"}, "dataset_id": "DS"}
    return job, artifacts, record


def test_completed_result_persists_and_survives_new_reader(tmp_path):
    job, artifacts, record = completed_job(tmp_path)
    manifest = persist_result_manifest(job, record)
    record["result_manifest"] = "result_manifest.json"
    reopened, loaded = validate_result(job, json.loads(json.dumps(record)))
    assert reopened == artifacts.resolve()
    assert loaded == manifest
    assert public_record(record)["result_available"] is True


def test_result_corruption_is_detected(tmp_path):
    job, artifacts, record = completed_job(tmp_path)
    persist_result_manifest(job, record)
    (artifacts / "analysis_report.json").write_text("{}", encoding="utf-8")
    with pytest.raises(AnalysisHistoryError, match="integrity check failed"):
        validate_result(job, record)


def test_active_analysis_cannot_be_deleted(tmp_path, monkeypatch):
    run_id = "b" * 32
    directory = tmp_path / run_id
    directory.mkdir()
    (directory / "job.json").write_text(json.dumps({"run_id": run_id, "status": "running"}), encoding="utf-8")
    monkeypatch.setattr(service, "JOBS_DIR", tmp_path)
    monkeypatch.setattr(service, "ACTIVE", {run_id})
    with pytest.raises(HTTPException) as caught:
        service.delete_analysis(run_id)
    assert caught.value.status_code == 409
    assert directory.is_dir()
