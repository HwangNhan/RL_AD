"""Durable analysis metadata and result-integrity helpers for local API jobs."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


RESULT_MANIFEST_SCHEMA = "rladpath-analysis-result-manifest-v1"


class AnalysisHistoryError(ValueError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_artifact_dir(job_dir: Path, artifact_reference: str) -> Path:
    path = (job_dir / artifact_reference).resolve()
    if job_dir.resolve() not in path.parents:
        raise AnalysisHistoryError("Result storage reference escapes analysis directory")
    if not path.is_dir():
        raise AnalysisHistoryError("Saved result directory is unavailable")
    return path


def persist_result_manifest(job_dir: Path, record: dict[str, Any]) -> dict[str, Any]:
    artifact_reference = record.get("artifact_dir")
    if not isinstance(artifact_reference, str):
        raise AnalysisHistoryError("Completed analysis has no result storage reference")
    artifact_dir = _safe_artifact_dir(job_dir, artifact_reference)
    files = {}
    for path in sorted(artifact_dir.iterdir()):
        if path.is_file():
            files[path.name] = {"sha256": _sha256(path), "size": path.stat().st_size}
    if "run_metadata.json" not in files:
        raise AnalysisHistoryError("Completed analysis is missing run metadata")
    manifest = {
        "schema_version": RESULT_MANIFEST_SCHEMA,
        "analysis_id": record["run_id"],
        "dataset_id": record.get("dataset_id") or record.get("parameters", {}).get("datasetId"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "result_storage_reference": artifact_reference,
        "files": files,
    }
    temporary = job_dir / "result_manifest.tmp"
    target = job_dir / "result_manifest.json"
    try:
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return manifest


def validate_result(job_dir: Path, record: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    path = job_dir / "result_manifest.json"
    if not path.is_file():
        raise AnalysisHistoryError("Saved result has no integrity manifest")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisHistoryError("Saved result integrity manifest is invalid") from exc
    if manifest.get("schema_version") != RESULT_MANIFEST_SCHEMA or manifest.get("analysis_id") != record.get("run_id"):
        raise AnalysisHistoryError("Saved result context is incompatible")
    dataset_id = record.get("dataset_id") or record.get("parameters", {}).get("datasetId")
    if manifest.get("dataset_id") != dataset_id:
        raise AnalysisHistoryError("Saved result dataset context mismatch")
    artifact_dir = _safe_artifact_dir(job_dir, manifest.get("result_storage_reference", ""))
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise AnalysisHistoryError("Saved result manifest contains no files")
    for name, expected in files.items():
        if not isinstance(name, str) or Path(name).name != name or not isinstance(expected, dict):
            raise AnalysisHistoryError("Saved result manifest contains an unsafe entry")
        artifact = artifact_dir / name
        if not artifact.is_file() or artifact.stat().st_size != expected.get("size") or _sha256(artifact) != expected.get("sha256"):
            raise AnalysisHistoryError(f"Saved result integrity check failed: {name}")
    return artifact_dir, manifest


def public_record(record: dict[str, Any]) -> dict[str, Any]:
    parameters = record.get("resolved_parameters") or record.get("parameters") or {}
    scenario = record.get("resolved_scenario") or {}
    return {
        "analysis_id": record.get("run_id"),
        "dataset_id": record.get("dataset_id") or parameters.get("datasetId"),
        "created_at": record.get("created_at"),
        "completed_at": record.get("finished_at"),
        "status": record.get("status"),
        "analysis_type": record.get("analysis_type") or "attack_path_analysis",
        "algorithm": record.get("algorithm") or parameters.get("algorithm"),
        "configuration": parameters,
        "random_seed": parameters.get("seed"),
        "source_id": scenario.get("sourceId"),
        "target_id": scenario.get("targetId"),
        "dataset_sha256": record.get("dataset_sha256"),
        "parser_version": record.get("parser_version"),
        "graph_schema_version": record.get("graph_schema_version"),
        "algorithm_config_version": record.get("algorithm_config_version"),
        "result_schema_version": RESULT_MANIFEST_SCHEMA if record.get("result_manifest") else None,
        "provenance": record.get("provenance"),
        "metrics": record.get("metrics"),
        "execution_duration_seconds": record.get("execution_duration_seconds"),
        "result_available": bool(record.get("result_manifest") or (record.get("status") == "completed" and record.get("artifact_dir"))),
        "parent_analysis_id": record.get("parent_analysis_id"),
    }
