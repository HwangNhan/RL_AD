"""Fail-closed publication and validation for verified research artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


MANIFEST_SCHEMA = "rladpath.research-artifact-manifest.v1"
POINTER_SCHEMA = "rladpath.research-current-pointer.v1"
REQUIRED_FILES = (
    "statistics/summary.json",
    "protocol/locked.json",
    "provenance/artifact_validation.json",
    "replay/validation.json",
    "reward/specification.json",
)


class ArtifactIntegrityError(ValueError):
    """Raised when a published artifact cannot be trusted."""


def file_sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _safe_relative(run_dir: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise ArtifactIntegrityError("Invalid manifest artifact path")
    candidate = (run_dir / relative).resolve()
    if not candidate.is_relative_to(run_dir.resolve()):
        raise ArtifactIntegrityError("Manifest artifact escapes run directory")
    return candidate


def build_manifest(run_dir: Path, run_id: str) -> dict[str, Any]:
    """Describe every persisted run file except the manifest itself."""
    files: dict[str, str] = {}
    for path in sorted(run_dir.rglob("*")):
        if path.is_file() and path.name != "artifact_manifest.json":
            relative = path.relative_to(run_dir).as_posix()
            files[relative] = file_sha256(path)
    missing = [name for name in REQUIRED_FILES if name not in files]
    if missing:
        raise ArtifactIntegrityError(f"Required artifacts missing: {', '.join(missing)}")
    return {
        "schema_version": MANIFEST_SCHEMA,
        "run_id": run_id,
        "required_files": list(REQUIRED_FILES),
        "files": files,
    }


def publish_current(research_root: Path, run_id: str) -> dict[str, Any]:
    """Write the manifest and the single canonical current pointer."""
    run_dir = (research_root / run_id).resolve()
    if not run_dir.is_dir() or run_dir.parent != research_root.resolve():
        raise ArtifactIntegrityError("Verified run directory does not exist")
    manifest = build_manifest(run_dir, run_id)
    manifest_path = run_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    summary_path = run_dir / "statistics/summary.json"
    pointer = {
        "schema_version": POINTER_SCHEMA,
        "run_id": run_id,
        "manifest": f"{run_id}/artifact_manifest.json",
        "manifest_sha256": file_sha256(manifest_path),
        "summary": "statistics/summary.json",
        "summary_checksum": file_sha256(summary_path),
        "validated": True,
    }
    (research_root / "current.json").write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
    return pointer


def validate_current(research_root: Path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    """Validate the canonical pointer, manifest, every declared file, and context."""
    pointer_path = research_root / "current.json"
    if not pointer_path.is_file():
        raise FileNotFoundError("No validated research run")
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    if pointer.get("schema_version") != POINTER_SCHEMA or pointer.get("validated") is not True:
        raise ArtifactIntegrityError("Current pointer schema or validation state is invalid")
    run_id = pointer.get("run_id")
    if not isinstance(run_id, str) or not run_id or not all(char.isalnum() or char in "_-" for char in run_id):
        raise ArtifactIntegrityError("Invalid run ID")
    run_dir = (research_root / run_id).resolve()
    if not run_dir.is_dir() or run_dir.parent != research_root.resolve():
        raise ArtifactIntegrityError("Current pointer references a missing or stale run")
    expected_manifest = f"{run_id}/artifact_manifest.json"
    if pointer.get("manifest") != expected_manifest:
        raise ArtifactIntegrityError("Manifest pointer does not match current run")
    manifest_path = research_root / expected_manifest
    if not manifest_path.is_file() or file_sha256(manifest_path) != pointer.get("manifest_sha256"):
        raise ArtifactIntegrityError("Artifact manifest is missing or its SHA-256 does not match")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != MANIFEST_SCHEMA or manifest.get("run_id") != run_id:
        raise ArtifactIntegrityError("Artifact manifest schema/context mismatch")
    required = manifest.get("required_files")
    files = manifest.get("files")
    if required != list(REQUIRED_FILES) or not isinstance(files, dict):
        raise ArtifactIntegrityError("Artifact manifest required-file contract mismatch")
    missing = [name for name in REQUIRED_FILES if name not in files]
    if missing:
        raise ArtifactIntegrityError(f"Required artifacts missing from manifest: {', '.join(missing)}")
    for relative, expected_hash in files.items():
        candidate = _safe_relative(run_dir, relative)
        if not candidate.is_file():
            raise ArtifactIntegrityError(f"Declared artifact is missing: {relative}")
        if not isinstance(expected_hash, str) or file_sha256(candidate) != expected_hash:
            raise ArtifactIntegrityError(f"Artifact SHA-256 mismatch: {relative}")
    summary_relative = pointer.get("summary")
    if summary_relative != "statistics/summary.json":
        raise ArtifactIntegrityError("Summary pointer is not canonical")
    summary_path = _safe_relative(run_dir, summary_relative)
    if file_sha256(summary_path) != pointer.get("summary_checksum"):
        raise ArtifactIntegrityError("Summary SHA-256 mismatch")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("run_id") != run_id:
        raise ArtifactIntegrityError("Summary run ID does not match current pointer")
    return pointer, manifest, run_dir
