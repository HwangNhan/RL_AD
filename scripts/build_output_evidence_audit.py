"""Audit outputs and build the compact Review 2 evidence index.

This command is deliberately non-destructive: it writes only the requested audit
and evidence index files. It never moves, removes, or rewrites source artifacts.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
BUNDLE = ROOT / "evidence" / "REVIEW2_20261029"
CANONICAL_FILE = OUTPUTS / "canonical" / "CANONICAL_ARTIFACTS.json"
INVENTORY_FILE = OUTPUTS / "OUTPUT_INVENTORY.csv"
DELETE_FILE = OUTPUTS / "DELETE_CANDIDATES.txt"

OFFICIAL_RUN = "20261024T021427Z"
PROTOCOL_RUN = "20261023T181102Z"
REQUALIFICATION_RUN = "20261024T011554Z"
A3_VALIDATION_RUN = "20261024T022749Z"
CHECKPOINT_C_RUN = "20261022T041030Z_70b1176b"
ACTIVE_ADSYNTH = {
    "UP_fb3a07b7b4ca445d": "deterministic train/development dataset (seed 2026102401)",
    "UP_27664bdaa11547c5": "deterministic holdout dataset (seed 2026102411)",
}

CANONICAL_SPECS = [
    ("official_choke_point_run", f"outputs/choke_point_predictor_test/{OFFICIAL_RUN}/attempt_1", OFFICIAL_RUN),
    ("official_choke_point_ledger", "outputs/choke_point_predictor_test/OFFICIAL_RUN.json", OFFICIAL_RUN),
    ("locked_choke_point_protocol", f"outputs/choke_point_protocol_v2/{PROTOCOL_RUN}", PROTOCOL_RUN),
    ("protocol_requalification", f"outputs/choke_point_protocol_v2_requalification/{REQUALIFICATION_RUN}", REQUALIFICATION_RUN),
    ("a3_validation", f"outputs/a3_real_v2/choke_point_validation/{A3_VALIDATION_RUN}", A3_VALIDATION_RUN),
    ("a3_evidence_registry", "outputs/a3_real_v2/evidence_registry.json", "A3_REAL_V2_COMPLETE_20261023"),
    ("a3_backing_snapshots", "outputs/a3_real_v2/snapshots", "A3_REAL_V2_COMPLETE_20261023"),
    ("adsynth_train_registered_dataset", "outputs/uploads/UP_fb3a07b7b4ca445d", "UP_fb3a07b7b4ca445d"),
    ("adsynth_holdout_registered_dataset", "outputs/uploads/UP_27664bdaa11547c5", "UP_27664bdaa11547c5"),
    ("checkpoint_c_pointer", "outputs/checkpoint_c/current_checkpoint_c.json", CHECKPOINT_C_RUN),
    ("checkpoint_c_source", f"outputs/checkpoint_c/{CHECKPOINT_C_RUN}", CHECKPOINT_C_RUN),
]

TEXT_SUFFIXES = {".json", ".jsonl", ".yaml", ".yml", ".csv", ".md", ".txt", ".ps1", ".py", ".tsx", ".ts", ".html"}
REFERENCE_ROOTS = ["configs", "src", "scripts", "tests", "frontend/src"]
REFERENCE_FILES = ["README.md", "run_app.py", "run_pipeline.py"]
RUN_RE = re.compile(r"(?:20\d{6}T\d{6}(?:\d{6})?Z(?:_[0-9a-f]+)?|UP_[0-9a-f]{16}|A3_REAL_V2_[A-Z_]+)")
OUTPUT_REF_RE = re.compile(r"outputs[\\/][A-Za-z0-9_.\\/\-]+")


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def walk_files(path: Path, *, strict: bool = True) -> list[Path]:
    if path.is_file():
        return [path]
    found: list[Path] = []
    def fail(error: OSError) -> None:
        if strict:
            raise error

    for base, _, names in os.walk(path, onerror=fail):
        base_path = Path(base)
        for name in names:
            found.append(base_path / name)
    return sorted(found, key=lambda value: rel(value).lower())


def describe_path(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "bytes": None, "sha256": None, "hash_mode": None, "file_count": None}
    if path.is_file():
        return {
            "exists": True,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "hash_mode": "file_sha256",
            "file_count": 1,
        }
    files = walk_files(path)
    digest = hashlib.sha256()
    total = 0
    for file in files:
        size = file.stat().st_size
        file_hash = sha256_file(file)
        child = file.relative_to(path).as_posix()
        digest.update(f"{child}\0{size}\0{file_hash}\n".encode("utf-8"))
        total += size
    return {
        "exists": True,
        "bytes": total,
        "sha256": digest.hexdigest(),
        "hash_mode": "tree_sha256_v1(path\\0bytes\\0file_sha256)",
        "file_count": len(files),
    }


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default


def dump_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_run_id(path: Path) -> str:
    matches = RUN_RE.findall(rel(path))
    if matches:
        return matches[-1]
    if path.is_file() and path.suffix.lower() == ".json" and path.stat().st_size <= 2_000_000:
        data = load_json(path, {})
        if isinstance(data, dict):
            for key in ("run_id", "official_run_id", "dataset_id", "id"):
                value = data.get(key)
                if isinstance(value, (str, int)):
                    return str(value)
    return ""


def build_reference_map() -> dict[str, set[str]]:
    refs: dict[str, set[str]] = defaultdict(set)
    candidates: list[Path] = []
    for root_name in REFERENCE_ROOTS:
        root = ROOT / root_name
        if root.exists():
            candidates.extend(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES)
    candidates.extend(ROOT / name for name in REFERENCE_FILES if (ROOT / name).is_file())
    # Output metadata can carry provenance links. Skip raw/model/prediction payloads.
    for path in walk_files(OUTPUTS, strict=False):
        if path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size > 5_000_000:
            continue
        lowered = rel(path).lower()
        if any(token in lowered for token in ("/snapshot/json/", "/models/", "predictions.jsonl", "q_table")):
            continue
        candidates.append(path)

    for source in candidates:
        if source in {INVENTORY_FILE, DELETE_FILE, CANONICAL_FILE}:
            continue
        try:
            text = source.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        source_rel = rel(source)
        found: set[str] = set()
        for match in OUTPUT_REF_RE.findall(text):
            normalized = match.replace("\\", "/").rstrip(".,;:)]}'\"")
            found.add(normalized)
        if source.name in {"current.json", "OFFICIAL_RUN.json"}:
            data = load_json(source, {})
            if isinstance(data, dict):
                for key in ("relative_path", "path", "manifest"):
                    value = data.get(key)
                    if isinstance(value, str):
                        candidate = Path(value)
                        if not candidate.is_absolute():
                            if value.replace("\\", "/").startswith("outputs/"):
                                target = ROOT / value
                            else:
                                target = source.parent / value
                            try:
                                found.add(rel(target))
                            except (OSError, ValueError):
                                pass
                official = data.get("official_run_id")
                if official:
                    found.add(f"outputs/choke_point_predictor_test/{official}")
        for target in found:
            target_path = ROOT / target
            try:
                normalized = rel(target_path)
            except (OSError, ValueError):
                normalized = target
            refs[normalized].add(source_rel)
            parent = Path(normalized)
            while parent.as_posix() not in {".", "outputs"}:
                parent = parent.parent
                refs[parent.as_posix()].add(source_rel)
    return refs


def canonical_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for role, relative, run_id in CANONICAL_SPECS:
        path = ROOT / relative
        details = describe_path(path)
        verification = "verified" if details["exists"] and details["sha256"] else "failed"
        if role == "checkpoint_c_source":
            verdict = load_json(path / "verdict.json", {})
            metadata = load_json(path / "benchmark_metadata.json", {})
            provenance_ok = isinstance(verdict, dict) and verdict.get("verdict") == "PASS" and bool(metadata)
            verification = "verified" if details["exists"] and details["sha256"] and provenance_ok else "failed"
        entries.append({
            "role": role,
            "path": relative,
            "run_id": run_id,
            **details,
            "verification": verification,
        })
    return entries


def build_canonical_registry(entries: list[dict[str, Any]]) -> dict[str, Any]:
    ledger = load_json(ROOT / "outputs/choke_point_predictor_test/OFFICIAL_RUN.json", {})
    adsynth_result = load_json(ROOT / "outputs/adsynth_generation_candidates/20261023T175755Z/RESULT.json", {})
    registry = {
        "schema_version": "rladpath.canonical-artifacts.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "non_destructive_audit": True,
        "official_run_id": ledger.get("official_run_id"),
        "active_deterministic_adsynth": adsynth_result.get("registered", {}),
        "entries": entries,
        "all_paths_exist": all(entry["exists"] for entry in entries),
        "all_hashes_verified": all(entry["verification"] == "verified" for entry in entries),
    }
    dump_json(CANONICAL_FILE, registry)
    return registry


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def refresh_bundle_hashes() -> None:
    checksum_rows = []
    for path in sorted(BUNDLE.iterdir(), key=lambda value: value.name.lower()):
        if path.is_file() and path.name != "SHA256.csv":
            checksum_rows.append({"relative_path": path.name, "sha256": sha256_file(path), "bytes": path.stat().st_size})
    write_csv(BUNDLE / "SHA256.csv", ["relative_path", "sha256", "bytes"], checksum_rows)


def build_evidence_bundle(canonical: dict[str, Any]) -> None:
    BUNDLE.mkdir(parents=True, exist_ok=True)
    official_dir = ROOT / f"outputs/choke_point_predictor_test/{OFFICIAL_RUN}/attempt_1"
    official_verdict = load_json(official_dir / "verdict.json", {})
    a3_summary = load_json(ROOT / f"outputs/a3_real_v2/choke_point_validation/{A3_VALIDATION_RUN}/validation_summary.json", {})
    protocol = load_json(ROOT / f"outputs/choke_point_protocol_v2/{PROTOCOL_RUN}/protocol.json", {})
    requalification = load_json(ROOT / f"outputs/choke_point_protocol_v2_requalification/{REQUALIFICATION_RUN}/summary.json", {})
    a3_registry = load_json(ROOT / "outputs/a3_real_v2/evidence_registry.json", {})
    generation = load_json(ROOT / "outputs/adsynth_generation_candidates/20261023T175755Z/RESULT.json", {})

    dataset_rows: list[dict[str, Any]] = []
    for dataset in a3_registry.get("datasets", []):
        dataset_rows.append({**dataset, "registration": "A3 evidence registry"})
    for dataset_id, role in ACTIVE_ADSYNTH.items():
        upload_path = ROOT / f"outputs/uploads/{dataset_id}/upload.json"
        upload = load_json(upload_path, {})
        closure_path = ROOT / f"outputs/uploads/{dataset_id}/conversion/registration_closure.json"
        closure = load_json(closure_path, {})
        dataset_rows.append({
            "dataset_id": dataset_id,
            "role": role,
            "source_type": upload.get("sourceProvenance", {}).get("source_type"),
            "empirical": upload.get("sourceProvenance", {}).get("empirical"),
            "source_zip_name": upload.get("sourceZipName"),
            "source_zip_sha256": upload.get("sha256"),
            "source_sha256": upload.get("sourceProvenance", {}).get("source_sha256"),
            "converter_version": upload.get("sourceProvenance", {}).get("converter_version"),
            "reload_equivalent": closure.get("reload_equivalent"),
            "upload_record": rel(upload_path),
            "registration": "active deterministic ADSynth generation plan",
        })
    dump_json(BUNDLE / "dataset-provenance.json", {
        "schema_version": "rladpath.review2-dataset-provenance.v1",
        "a3_bundle": a3_registry.get("bundle"),
        "a3_integrity": a3_registry.get("bundle_integrity"),
        "adsynth_generation_status": generation.get("status"),
        "datasets": dataset_rows,
    })

    adsynth_summary = {
        "protocol_run_id": PROTOCOL_RUN,
        "protocol_status": protocol.get("status", "locked"),
        "requalification_run_id": REQUALIFICATION_RUN,
        "requalification": requalification,
        "official_run_id": OFFICIAL_RUN,
        "official_verdict": official_verdict.get("verdict"),
        "test_task_count": official_verdict.get("test_task_count"),
        "comparison_metric": official_verdict.get("comparison_metric"),
        "win_tie_loss": official_verdict.get("win_tie_loss", []),
        "statistical_claims": official_verdict.get("statistical_claims"),
    }
    dump_json(BUNDLE / "adsynth-benchmark-summary.json", adsynth_summary)
    write_csv(BUNDLE / "adsynth-benchmark-summary.csv", ["challenger", "baseline", "metric", "tie_tolerance", "win", "tie", "loss"], official_verdict.get("win_tie_loss", []))

    method_rows: list[dict[str, Any]] = []
    method_path = official_dir / "method_comparison.csv"
    if method_path.is_file():
        with method_path.open("r", encoding="utf-8-sig", newline="") as stream:
            method_rows = list(csv.DictReader(stream))
    choke_summary = {
        "run_id": OFFICIAL_RUN,
        "attempt": 1,
        "verdict": official_verdict,
        "methods": method_rows,
        "source": rel(official_dir),
        "note": "Summary only; predictions and replay JSONL remain external canonical references.",
    }
    dump_json(BUNDLE / "choke-point-official-summary.json", choke_summary)
    if method_rows:
        write_csv(BUNDLE / "choke-point-official-summary.csv", list(method_rows[0]), method_rows)
    else:
        write_csv(BUNDLE / "choke-point-official-summary.csv", ["status"], [{"status": "unavailable"}])

    dump_json(BUNDLE / "a3-validation-summary.json", {
        "run_id": A3_VALIDATION_RUN,
        "source": f"outputs/a3_real_v2/choke_point_validation/{A3_VALIDATION_RUN}/validation_summary.json",
        "summary": a3_summary,
    })

    event_rows: list[dict[str, Any]] = []
    a3_bundle_root = ROOT / str(a3_registry.get("bundle", ""))
    for scenario in a3_registry.get("scenarios", []):
        for evidence in scenario.get("dc_event_evidence", []):
            source = a3_bundle_root / evidence["path"]
            event_rows.append({
                "scenario_id": scenario.get("scenario_id"),
                "relative_path": source.relative_to(ROOT).as_posix() if source.is_relative_to(ROOT) else str(source),
                "sha256": evidence.get("sha256"),
                "bytes": evidence.get("bytes"),
                "exists": source.is_file(),
                "evidence_role": "DC event or audit corroboration; absence is not interpreted as zero detection probability",
            })
    write_csv(BUNDLE / "windows-event-evidence-summary.csv", ["scenario_id", "relative_path", "sha256", "bytes", "exists", "evidence_role"], event_rows)

    known_issues = {
        "schema_version": "rladpath.review2-known-issues.v1",
        "issues": [
            {"id": "OUTPUT_HISTORY_MIXED", "status": "open", "detail": "outputs contains canonical, registered raw data, caches, development and superseded runs; deletion awaits review."},
            {"id": "OLD_CONVERTER_IDS", "status": "archive_proposed", "detail": "Earlier converter registrations are retained because some configs or audit records still reference them."},
            {"id": "CHECKPOINT_C_SCOPE", "status": "bounded", "detail": "Checkpoint C is a locked synthetic benchmark and does not establish general superiority or A3 empirical superiority."},
            {"id": "CHOKE_OFFICIAL_RESULT", "status": "baseline_advantage", "detail": "Official four-task choke-point run reports baseline_advantage and no statistical superiority claim."},
        ],
    }
    dump_json(BUNDLE / "known-issues.json", known_issues)
    dump_json(BUNDLE / "limitations.json", {
        "schema_version": "rladpath.review2-limitations.v1",
        "limitations": [
            "The compact bundle is an index and summary; raw datasets, EVTX, predictions JSONL, Q-tables and grid runs remain at hashed external paths.",
            "ADSynth data is synthetic and is not an AD collection log.",
            "The official choke-point evaluation has four held-out tasks and supports no generalization or superiority claim.",
            "A3 validation is an empirical case study with no statistical superiority claim.",
            "A successful TGS request does not prove credential recovery, account control or privilege escalation.",
            "Path-survey coverage does not prove a global choke point.",
            "No file was deleted or moved by this audit.",
        ],
    })
    (BUNDLE / "test-summary.txt").write_text(
        "Registry/evidence tests: PENDING (updated after audit validation).\n"
        "This bundle creation command does not run training or benchmarks.\n",
        encoding="utf-8",
    )
    (BUNDLE / "README.md").write_text(
        "# RL-ADPath Review 2 evidence bundle\n\n"
        "This compact bundle contains summaries and hash indexes only. Large raw datasets, EVTX, "
        "prediction traces, Q-tables, and development grids are referenced from their original paths.\n\n"
        f"- Official choke-point run: `{OFFICIAL_RUN}` (`baseline_advantage`; four held-out tasks)\n"
        f"- Locked protocol: `{PROTOCOL_RUN}`\n"
        f"- Requalification: `{REQUALIFICATION_RUN}`\n"
        f"- A3 validation: `{A3_VALIDATION_RUN}` (empirical case study)\n"
        f"- Checkpoint C: `{CHECKPOINT_C_RUN}` (locked synthetic benchmark)\n\n"
        "Use `EVIDENCE_MANIFEST.json` for the canonical external references and `SHA256.csv` "
        "to verify this compact bundle. No artifact was deleted or moved while creating it.\n",
        encoding="utf-8",
    )

    external = [
        {key: value for key, value in entry.items() if key != "exists"}
        for entry in canonical["entries"]
    ]
    manifest = {
        "schema_version": "rladpath.review2-evidence-manifest.v1",
        "bundle_id": "REVIEW2_20261029",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "external_canonical_references": external,
        "large_payload_policy": "referenced_by_path_sha256_bytes_not_copied",
        "excluded_payload_classes": ["raw_dataset", "EVTX", "predictions_jsonl", "Q_table", "grid_search_runs", "development_runs"],
        "broken_external_references": [entry["path"] for entry in canonical["entries"] if not entry["exists"]],
    }
    dump_json(BUNDLE / "EVIDENCE_MANIFEST.json", manifest)
    refresh_bundle_hashes()


def category_for(path: Path, canonical_prefixes: list[str]) -> tuple[str, str, str, str]:
    relative = rel(path)
    lowered = relative.lower()
    if any(relative == prefix or relative.startswith(prefix + "/") for prefix in canonical_prefixes):
        return "canonical", "verified_canonical", "retain", "Path is locked by the canonical artifact registry."
    if lowered.startswith("outputs/uploads/"):
        dataset_root = "/".join(relative.split("/")[:3])
        if (ROOT / dataset_root / "SUPERSEDED.json").is_file():
            return "superseded", "superseded_registered_copy", "propose_archive", "Superseded marker exists; retained for provenance and review."
        return "raw_or_registered_dataset", "registered", "retain", "Registered dataset bytes, manifest, provenance or build receipt."
    if lowered.startswith("outputs/a3_real_v2/snapshots/"):
        return "raw_or_registered_dataset", "registered_a3", "retain", "A3 backing snapshot or source evidence."
    if "audit4_incomplete" in lowered or "incomplete" in path.name.lower():
        return "incomplete", "incomplete", "propose_archive", "Explicit incomplete marker; preserve until review."
    if lowered.startswith("outputs/choke_point_predictor/"):
        return "development", "development_grid", "propose_archive", "Predictor development/grid run outside the official ledger."
    if any(token in lowered for token in ("/20261024t022647z", "/20261024t022658z", "sample_first_task")):
        return "superseded", "superseded_by_locked_run", "propose_archive", "Named predecessor requested for archive review."
    if lowered.startswith("outputs/graph_cache/"):
        return "derived_reproducible", "cache", "delete_candidate", "Graph cache is reproducible from registered datasets."
    if lowered.startswith("outputs/app_sessions/") or lowered.startswith("outputs/ui_result_repair/"):
        return "development", "diagnostic", "delete_candidate", "Local application/diagnostic output; retain only if referenced."
    if lowered.startswith("outputs/analysis_tasks/") or lowered.startswith("outputs/api_jobs/") or lowered.startswith("outputs/upload_analysis/"):
        return "working", "runtime_history", "retain", "Persistent task/job history used by API history."
    if lowered.startswith("outputs/paper_evidence/") or lowered.startswith("outputs/research_"):
        return "derived_reproducible", "research_output", "review_archive", "Derived research output; current pointers and references must be respected."
    if lowered.startswith("outputs/a3_current/"):
        return "superseded", "legacy_a3", "propose_archive", "Legacy A3 output retained for historical provenance."
    if lowered.startswith("outputs/canonical/") or relative in {"outputs/OUTPUT_INVENTORY.csv", "outputs/DELETE_CANDIDATES.txt"}:
        return "working", "audit_control", "retain", "Cleanup audit control file."
    if path.is_dir():
        try:
            if not any(path.iterdir()):
                return "derived_reproducible", "empty", "delete_candidate", "Empty output directory with no payload."
        except PermissionError:
            return "unknown", "access_requires_review", "retain_pending_review", "Directory could not be inspected without elevated read access."
    return "unknown", "requires_review", "retain_pending_review", "No safe classification rule; no deletion proposed."


def build_inventory(canonical: dict[str, Any], refs: dict[str, set[str]]) -> tuple[dict[str, int], list[str], int]:
    canonical_prefixes = [entry["path"] for entry in canonical["entries"]]
    paths: list[Path] = []
    for base, dirnames, filenames in os.walk(OUTPUTS):
        base_path = Path(base)
        paths.extend(base_path / name for name in dirnames)
        paths.extend(base_path / name for name in filenames)
    paths = sorted(set(paths), key=lambda value: rel(value).lower())
    rows: list[dict[str, Any]] = []
    category_bytes: dict[str, int] = defaultdict(int)
    delete_candidates: list[str] = []
    reclaimable = 0
    file_sizes: dict[Path, int] = {}
    for path in paths:
        if path.is_file():
            try:
                file_sizes[path] = path.stat().st_size
            except OSError:
                file_sizes[path] = 0
    for path in paths:
        relative = rel(path)
        is_file = path.is_file()
        if is_file:
            size = file_sizes.get(path, 0)
        else:
            size = sum(value for child, value in file_sizes.items() if path in child.parents)
        try:
            modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        except OSError:
            modified = ""
        category, status, action, reason = category_for(path, canonical_prefixes)
        references = sorted(refs.get(relative, set()))
        if action == "delete_candidate" and references:
            action = "retain_referenced"
            reason = "Reproducible/development artifact is referenced; do not delete until the reference is retired."
        if is_file:
            category_bytes[category] += size
            if action == "delete_candidate" and category in {"derived_reproducible", "development"}:
                delete_candidates.append(relative)
                reclaimable += size
        rows.append({
            "relative_path": relative,
            "file_or_directory": "file" if is_file else "directory",
            "bytes": size,
            "modified_time": modified,
            "run_id": extract_run_id(path),
            "category": category,
            "referenced_by": ";".join(references),
            "status": status,
            "proposed_action": action,
            "reason": reason,
        })
    fields = ["relative_path", "file_or_directory", "bytes", "modified_time", "run_id", "category", "referenced_by", "status", "proposed_action", "reason"]
    write_csv(INVENTORY_FILE, fields, rows)
    DELETE_FILE.write_text(
        "# Proposed delete candidates — REVIEW REQUIRED\n"
        "# No file was deleted or moved. Criteria: non-canonical, unreferenced, reproducible, and not raw/official/registry/audit evidence.\n"
        f"# Candidate files: {len(delete_candidates)}\n"
        f"# Potential bytes: {reclaimable}\n\n"
        + "\n".join(delete_candidates)
        + ("\n" if delete_candidates else ""),
        encoding="utf-8",
    )
    return dict(category_bytes), delete_candidates, reclaimable


def validate_bundle(canonical: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    for entry in canonical["entries"]:
        current = describe_path(ROOT / entry["path"])
        if not current["exists"]:
            failures.append(f"missing canonical path: {entry['path']}")
        elif current["sha256"] != entry["sha256"]:
            failures.append(f"canonical hash changed: {entry['path']}")
    manifest = load_json(BUNDLE / "EVIDENCE_MANIFEST.json", {})
    if manifest.get("broken_external_references"):
        failures.append("evidence manifest reports broken external references")
    with (BUNDLE / "SHA256.csv").open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            path = BUNDLE / row["relative_path"]
            if not path.is_file():
                failures.append(f"missing bundle file: {row['relative_path']}")
            elif sha256_file(path) != row["sha256"]:
                failures.append(f"bundle hash mismatch: {row['relative_path']}")
    return {"passed": not failures, "failures": failures}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--refresh-bundle-hashes", action="store_true")
    args = parser.parse_args()
    if args.refresh_bundle_hashes:
        refresh_bundle_hashes()
        return 0
    if args.validate_only:
        canonical = load_json(CANONICAL_FILE, {})
        result = validate_bundle(canonical)
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1

    entries = canonical_entries()
    canonical = build_canonical_registry(entries)
    build_evidence_bundle(canonical)
    refs = build_reference_map()
    category_bytes, candidates, reclaimable = build_inventory(canonical, refs)
    # Second pass records the inventory and delete-list control files themselves.
    refs = build_reference_map()
    category_bytes, candidates, reclaimable = build_inventory(canonical, refs)
    validation = validate_bundle(canonical)
    report = {
        "canonical_paths": len(entries),
        "canonical_ok": canonical["all_paths_exist"] and canonical["all_hashes_verified"],
        "bundle_validation": validation,
        "category_bytes": category_bytes,
        "delete_candidate_files": len(candidates),
        "potential_reclaimable_bytes": reclaimable,
    }
    print(json.dumps(report, indent=2))
    return 0 if report["canonical_ok"] and validation["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
