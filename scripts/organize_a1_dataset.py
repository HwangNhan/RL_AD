#!/usr/bin/env python3
"""
organize_a1_dataset.py

Organizes raw SharpHound lab snapshots from datasets/A1/lab/ (or datasets/A1/source/lab_original/)
into the standardized RL-ADPath dataset structure.

Usage:
    python scripts/organize_a1_dataset.py                # execute
    python scripts/organize_a1_dataset.py --dry-run      # preview only
    python scripts/organize_a1_dataset.py --verify-only  # verify existing structure
"""

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import sys
import yaml
from collections import OrderedDict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from rladpath.data.quality import V3_QUALITY
from rladpath.data.manifest import verify_manifest

# ────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ────────────────────────────────────────────────────────────────────

SNAPSHOT_MAP = OrderedDict([
    ("B0", {"prefix": "B0-check-", "dest": "B0_BASELINE", "role": "baseline",
            "vulnerability": None, "target": None}),
    ("A1", {"prefix": "A1-check-", "dest": "V1_ASREP", "role": "isolated_vulnerability",
            "vulnerability": "ASREP_ROAST", "target": "LAB.ASREP01"}),
    ("K1", {"prefix": "K1-check-", "dest": "V2_KERBEROAST", "role": "isolated_vulnerability",
            "vulnerability": "KERBEROAST", "target": "LAB.SVC01"}),
    ("P1", {"prefix": "P1-check-", "dest": "V3_LOCAL_ADMIN", "role": "isolated_vulnerability",
            "vulnerability": "EXCESSIVE_LOCAL_ADMIN", "target": "LAB.PTH01"}),
])

JSON_TYPES = ["computers", "containers", "domains", "gpos", "groups", "ous", "sites", "siteservers", "users"]

METADATA_FILES = ["Collection.json"]
METADATA_PATTERNS = ["_compstatus.csv", "collector-console.txt", "collector-help.txt"]
EVIDENCE_EXTENSIONS = [".bin"]

# ────────────────────────────────────────────────────────────────────
# HELPERS
# ────────────────────────────────────────────────────────────────────

def sha256_file(filepath):
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def find_source_dir(a1_dir):
    """Find the lab source directory (either lab/ or source/lab_original/)."""
    lab_original = os.path.join(a1_dir, "source", "lab_original")
    lab_direct = os.path.join(a1_dir, "lab")
    if os.path.isdir(lab_original):
        return lab_original
    elif os.path.isdir(lab_direct):
        return lab_direct
    else:
        return None


def discover_snapshots(source_dir):
    """Discover snapshot directories matching expected prefixes."""
    found = {}
    errors = []

    for key, cfg in SNAPSHOT_MAP.items():
        prefix = cfg["prefix"]
        matches = [d for d in os.listdir(source_dir)
                    if os.path.isdir(os.path.join(source_dir, d)) and d.startswith(prefix)]
        if len(matches) == 0:
            errors.append(f"Missing snapshot for {key} (prefix: {prefix})")
        elif len(matches) > 1:
            errors.append(f"Duplicate snapshots for {key}: {matches}")
        else:
            found[key] = matches[0]

    return found, errors


def find_bloodhound_dir(snapshot_path):
    """Find the *_BloodHound subdirectory inside a snapshot."""
    for d in os.listdir(snapshot_path):
        full = os.path.join(snapshot_path, d)
        if os.path.isdir(full) and d.endswith("_BloodHound"):
            return full
    return None


def classify_files(snapshot_path, bh_dir):
    """Classify files in a snapshot into json, metadata, evidence."""
    result = {"json": [], "metadata": [], "evidence": []}

    # JSON files from BloodHound directory
    if bh_dir:
        for f in sorted(os.listdir(bh_dir)):
            fp = os.path.join(bh_dir, f)
            if os.path.isfile(fp) and f.endswith(".json"):
                result["json"].append(fp)

    # Metadata and evidence from snapshot root
    for f in sorted(os.listdir(snapshot_path)):
        fp = os.path.join(snapshot_path, f)
        if os.path.isdir(fp):
            continue

        if f == "Collection.json":
            result["metadata"].append(fp)
        elif any(f.endswith(pat) for pat in METADATA_PATTERNS):
            result["metadata"].append(fp)
        elif any(f.endswith(ext) for ext in EVIDENCE_EXTENSIONS):
            result["evidence"].append(fp)

    return result


def count_json_objects(json_path):
    """Count objects in a BloodHound JSON file's 'data' array."""
    try:
        with open(json_path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        arr = data.get("data", [])
        return len(arr)
    except Exception:
        return -1


def read_collection_json(path):
    """Parse Collection.json metadata."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def parse_compstatus(path):
    """Parse compstatus CSV and extract machine availability."""
    online = []
    offline = []
    errors = []
    non_windows = []

    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            seen = set()
            for row in reader:
                name = row.get("ComputerName", "").strip()
                task = row.get("Task", "").strip()
                status = row.get("Status", "").strip()

                if task != "ComputerAvailability":
                    continue
                if name in seen:
                    continue
                seen.add(name)

                if status == "Success":
                    online.append(name)
                elif status == "NonWindowsOS":
                    non_windows.append(name)
                elif status in ("PortNotOpen", "Timeout", "Error"):
                    offline.append(name)
                else:
                    errors.append(f"{name}: {status}")
    except Exception as e:
        errors.append(f"CSV parse error: {e}")

    return {"online": sorted(online), "offline": sorted(offline),
            "non_windows": sorted(non_windows), "errors": errors}


# ────────────────────────────────────────────────────────────────────
# MANIFEST AND REGISTRY GENERATION
# ────────────────────────────────────────────────────────────────────

def build_manifest(key, cfg, classified, snapshot_path, dest_json_dir):
    """Build a manifest dict for one snapshot."""
    collection_files = [f for f in classified["metadata"]
                        if os.path.basename(f) == "Collection.json"]
    col = read_collection_json(collection_files[0]) if collection_files else {}

    compstatus_files = [f for f in classified["metadata"]
                        if os.path.basename(f).endswith("_compstatus.csv")]
    avail = parse_compstatus(compstatus_files[0]) if compstatus_files else {
        "online": [], "offline": [], "non_windows": [], "errors": ["compstatus.csv not found"]}

    # Count objects per JSON type
    counts = {}
    total = 0
    json_sha256 = {}
    for jp in classified["json"]:
        basename = os.path.basename(jp)
        # Determine type from filename suffix
        for jt in JSON_TYPES:
            if basename.endswith(f"_{jt}.json"):
                c = count_json_objects(jp)
                counts[jt] = c
                total += max(c, 0)
                json_sha256[basename] = sha256_file(jp)
                break

    completeness = col.get("DataCompleteness", "Not yet reviewed")
    if completeness == "Not yet reviewed":
        completeness_status = "not_reviewed"
    elif completeness == "Complete":
        completeness_status = "complete"
    else:
        completeness_status = completeness

    manifest = OrderedDict()
    manifest["dataset_id"] = f"A1_{cfg['dest']}"
    manifest["stage"] = "A1"
    manifest["role"] = cfg["role"]
    if cfg["role"] != "baseline":
        manifest["baseline"] = "B0_BASELINE"
    manifest["scenario"] = key
    manifest["vulnerability"] = cfg["vulnerability"]
    manifest["target"] = cfg["target"]

    manifest["collection"] = OrderedDict([
        ("configuration_id", col.get("ConfigurationId", "")),
        ("collector_account", col.get("CollectorAccount", "")),
        ("collector_host", col.get("CollectorHost", "")),
        ("sharphound_version", col.get("SharpHoundFileVersion", "")),
        ("collection_methods", col.get("CollectionMethods", "")),
        ("utc_started", col.get("UtcStarted", "")),
        ("utc_completed", col.get("UtcCompleted", "")),
        ("exit_code", col.get("CollectorExitCode", -1)),
        ("completeness", completeness_status),
    ])

    manifest["counts"] = OrderedDict()
    for jt in JSON_TYPES:
        manifest["counts"][jt] = counts.get(jt, 0)
    manifest["counts"]["total"] = total

    manifest["availability"] = OrderedDict([
        ("expected_or_observed_online", avail["online"]),
        ("observed_offline", avail["offline"]),
        ("non_windows", avail["non_windows"]),
        ("errors", avail["errors"]),
    ])

    manifest["integrity"] = OrderedDict([
        ("json_sha256", json_sha256),
    ])

    # Add expected_changes, expected_findings, limitations for vulnerability snapshots
    if key == "A1":
        manifest["expected_changes"] = [
            "LAB.ASREP01 enabled false -> true",
            "LAB.ASREP01 dontreqpreauth false -> true",
        ]
        manifest["expected_findings"] = ["ASREP_ROASTABLE"]
    elif key == "K1":
        manifest["expected_changes"] = [
            "LAB.SVC01 enabled false -> true",
            "LAB.SVC01 hasspn false -> true",
            "MSSQL SPN added to LAB.SVC01",
            "LAB.SVC01 added to GG_RLAD_WIN02_ADMINS",
        ]
        manifest["expected_findings"] = ["KERBEROASTABLE"]
        manifest["limitations"] = [
            "WIN02 was unavailable, therefore local administrator data may be incomplete",
        ]
    elif key == "P1":
        manifest["expected_changes"] = [
            "LAB.PTH01 enabled false -> true",
            "LAB.PTH01 added to GG_RLAD_WIN01_ADMINS",
            "LAB.PTH01 added to GG_RLAD_WIN02_ADMINS",
        ]
        manifest["expected_findings"] = ["EXCESSIVE_LOCAL_ADMIN"]
        manifest["limitations"] = [
            "Pass-the-Hash is not verified",
            "Collector account differs from baseline",
        ]
        manifest.update(V3_QUALITY)

    return manifest


def build_registry(manifests):
    """Build registry.yaml from all manifests."""
    registry = OrderedDict()
    registry["stage"] = "A1"
    registry["status"] = "preliminary"
    registry["description"] = "Initial isolated AD lab snapshots"
    registry["snapshots"] = OrderedDict()

    for key, cfg in SNAPSHOT_MAP.items():
        dest = cfg["dest"]
        m = manifests.get(key, {})
        col = m.get("collection", {})

        entry = OrderedDict()
        entry["role"] = cfg["role"]
        if cfg["role"] != "baseline":
            entry["baseline"] = "B0_BASELINE"
        entry["input_dir"] = f"{dest}/json"
        entry["metadata_dir"] = f"{dest}/metadata"
        entry["collector"] = col.get("collector_account", "")
        entry["object_count"] = m.get("counts", {}).get("total", 0)
        entry["completeness"] = col.get("completeness", "not_reviewed")
        for field in ('quality_status', 'comparison_validity', 'limitations', 'allowed_claims', 'disallowed_claims'):
            if field in m:
                entry[field] = m[field]

        if cfg["vulnerability"]:
            entry["vulnerability"] = cfg["vulnerability"]
            entry["target"] = cfg["target"]

        # Warnings
        warnings = []
        avail = m.get("availability", {})
        offline = avail.get("observed_offline", [])
        for machine in offline:
            warnings.append(f"{machine} was unavailable during collection")

        if key == "K1" and any("WIN02" in x for x in offline):
            warnings.append("AdminTo WIN02 could not be fully verified")
        if key == "P1":
            b0_collector = manifests.get("B0", {}).get("collection", {}).get("collector_account", "")
            p1_collector = col.get("collector_account", "")
            if b0_collector and p1_collector and b0_collector != p1_collector:
                warnings.append("Collector differs from baseline")
                warnings.append("Direct comparison with B0 may be biased")
            warnings.append("Pass-the-Hash is not verified")

        if warnings:
            entry["warnings"] = warnings

        registry["snapshots"][dest] = entry

    return registry


# ────────────────────────────────────────────────────────────────────
# YAML HELPERS (preserve ordering)
# ────────────────────────────────────────────────────────────────────

def represent_ordereddict(dumper, data):
    return dumper.represent_mapping('tag:yaml.org,2002:map', data.items())

yaml.add_representer(OrderedDict, represent_ordereddict)


# ────────────────────────────────────────────────────────────────────
# MAIN EXECUTION
# ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Organize A1 lab dataset")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    parser.add_argument("--verify-only", action="store_true", help="Verify existing structure only")
    args = parser.parse_args()

    # Resolve paths
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    a1_dir = os.path.join(repo_root, "datasets", "A1")

    print("=" * 70)
    print("RL-ADPath A1 Dataset Organizer")
    print("=" * 70)
    print(f"Repository root: {repo_root}")
    print(f"A1 directory:    {a1_dir}")
    print(f"Mode:            {'DRY RUN' if args.dry_run else 'VERIFY ONLY' if args.verify_only else 'EXECUTE'}")
    print()

    # ── Step 1: Find source directory ──
    source_dir = find_source_dir(a1_dir)
    if not source_dir:
        print("ERROR: Cannot find lab data at datasets/A1/lab/ or datasets/A1/source/lab_original/")
        sys.exit(1)
    print(f"Source directory: {source_dir}")

    # ── Step 2: Discover snapshots ──
    found, errors = discover_snapshots(source_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        sys.exit(1)

    print(f"\nDiscovered {len(found)} snapshots:")
    for key, dirname in found.items():
        print(f"  {key} -> {dirname}")

    # ── Step 3: Pre-compute SHA-256 of ALL source JSON files ──
    print("\n--- Pre-copy SHA-256 checksums ---")
    source_hashes = {}
    for key, dirname in found.items():
        snap_path = os.path.join(source_dir, dirname)
        bh_dir = find_bloodhound_dir(snap_path)
        if not bh_dir:
            print(f"ERROR: No *_BloodHound directory found in {dirname}")
            sys.exit(1)

        for f in sorted(os.listdir(bh_dir)):
            fp = os.path.join(bh_dir, f)
            if os.path.isfile(fp) and f.endswith(".json"):
                h = sha256_file(fp)
                source_hashes[(key, f)] = h
                print(f"  [{key}] {f}: {h[:16]}...")

    # ── Step 4: Classify files per snapshot ──
    classifications = {}
    for key, dirname in found.items():
        snap_path = os.path.join(source_dir, dirname)
        bh_dir = find_bloodhound_dir(snap_path)
        classified = classify_files(snap_path, bh_dir)
        classifications[key] = classified

        print(f"\n  [{key}] JSON files: {len(classified['json'])}")
        if len(classified['json']) != 9:
            print(f"    WARNING: Expected 9 JSON files, found {len(classified['json'])}")
        print(f"  [{key}] Metadata files: {len(classified['metadata'])}")
        print(f"  [{key}] Evidence files: {len(classified['evidence'])}")

    if args.verify_only:
        for key, cfg in SNAPSHOT_MAP.items():
            dest = Path(a1_dir) / cfg['dest']
            valid, message = verify_manifest(dest / 'json', dest / 'manifest.yaml')
            if not valid:
                raise ValueError(message)
            for name, expected_hash in ((name, value) for (snapshot, name), value in source_hashes.items() if snapshot == key):
                if sha256_file(dest / 'json' / name) != expected_hash:
                    raise ValueError(f'Source/copy mismatch: {dest / "json" / name}')
        print("[VERIFY ONLY] All source/copy checksums and manifests verified; no writes.")
        sys.exit(0)

    # ── Step 5: Move lab/ to source/lab_original/ if needed ──
    lab_direct = os.path.join(a1_dir, "lab")
    lab_original = os.path.join(a1_dir, "source", "lab_original")

    if os.path.isdir(lab_direct) and not os.path.isdir(lab_original):
        print(f"\n--- Moving lab/ -> source/lab_original/ ---")
        if not args.dry_run:
            os.makedirs(os.path.join(a1_dir, "source"), exist_ok=True)
            shutil.move(lab_direct, lab_original)
            source_dir = lab_original
            print("  Done.")
        else:
            print("  [DRY RUN] Would move lab/ to source/lab_original/")
            source_dir = lab_direct  # keep using lab/ for dry-run

    # Re-discover after potential move
    found, _ = discover_snapshots(source_dir)

    # ── Step 6: Create standardized directories and copy files ──
    print("\n--- Creating standardized structure ---")
    manifests = {}
    copy_log = []

    for key, dirname in found.items():
        cfg = SNAPSHOT_MAP[key]
        dest_name = cfg["dest"]
        snap_path = os.path.join(source_dir, dirname)
        bh_dir = find_bloodhound_dir(snap_path)
        classified = classify_files(snap_path, bh_dir)

        dest_base = os.path.join(a1_dir, dest_name)
        dest_json = os.path.join(dest_base, "json")
        dest_meta = os.path.join(dest_base, "metadata")
        dest_evid = os.path.join(dest_base, "evidence")

        for d in [dest_json, dest_meta, dest_evid]:
            if not args.dry_run:
                os.makedirs(d, exist_ok=True)
            else:
                print(f"  [DRY RUN] mkdir {d}")

        # Copy JSON files
        for fp in classified["json"]:
            basename = os.path.basename(fp)
            dest_fp = os.path.join(dest_json, basename)
            if not os.path.exists(dest_fp):
                if not args.dry_run:
                    shutil.copy2(fp, dest_fp)
                copy_log.append(f"  COPY {fp} -> {dest_fp}")

        # Copy metadata
        for fp in classified["metadata"]:
            basename = os.path.basename(fp)
            dest_fp = os.path.join(dest_meta, basename)
            if not os.path.exists(dest_fp):
                if not args.dry_run:
                    shutil.copy2(fp, dest_fp)
                copy_log.append(f"  COPY {fp} -> {dest_fp}")

        # Copy evidence
        for fp in classified["evidence"]:
            basename = os.path.basename(fp)
            dest_fp = os.path.join(dest_evid, basename)
            if not os.path.exists(dest_fp):
                if not args.dry_run:
                    shutil.copy2(fp, dest_fp)
                copy_log.append(f"  COPY {fp} -> {dest_fp}")

        # Build manifest
        manifest = build_manifest(key, cfg, classified, snap_path, dest_json)
        existing_manifest = Path(dest_base) / 'manifest.yaml'
        if existing_manifest.is_file():
            existing = yaml.safe_load(existing_manifest.read_text(encoding='utf-8'))
            if existing.get('integrity') != manifest['integrity']:
                raise ValueError(f'Refusing to replace conflicting manifest: {existing_manifest}')
            if 'expected_semantic_changes' in existing:
                manifest['expected_semantic_changes'] = existing['expected_semantic_changes']
        manifests[key] = manifest

    if copy_log:
        print(f"\n  {len(copy_log)} file operations:")
        for line in copy_log[:20]:
            print(line)
        if len(copy_log) > 20:
            print(f"  ... and {len(copy_log) - 20} more")

    # ── Step 7: Write manifest.yaml per snapshot ──
    print("\n--- Writing manifest.yaml files ---")
    for key, cfg in SNAPSHOT_MAP.items():
        dest_name = cfg["dest"]
        manifest_path = os.path.join(a1_dir, dest_name, "manifest.yaml")
        if not args.dry_run:
            with open(manifest_path, "w", encoding="utf-8") as f:
                yaml.dump(manifests[key], f, default_flow_style=False, allow_unicode=True, width=120)
            print(f"  Written: {manifest_path}")
        else:
            print(f"  [DRY RUN] Would write: {manifest_path}")

    # ── Step 8: Write registry.yaml ──
    print("\n--- Writing registry.yaml ---")
    registry = build_registry(manifests)
    registry_path = os.path.join(a1_dir, "registry.yaml")
    if not args.dry_run:
        with open(registry_path, "w", encoding="utf-8") as f:
            yaml.dump(registry, f, default_flow_style=False, allow_unicode=True, width=120)
        print(f"  Written: {registry_path}")
    else:
        print(f"  [DRY RUN] Would write: {registry_path}")

    # ── Step 9: Post-copy SHA-256 verification ──
    if not args.dry_run:
        print("\n--- Post-copy integrity verification ---")
        all_ok = True
        for key, cfg in SNAPSHOT_MAP.items():
            dest_json = os.path.join(a1_dir, cfg["dest"], "json")
            if not os.path.isdir(dest_json):
                print(f"  ERROR: {dest_json} does not exist")
                all_ok = False
                continue
            for f in sorted(os.listdir(dest_json)):
                fp = os.path.join(dest_json, f)
                if not f.endswith(".json"):
                    continue
                dest_hash = sha256_file(fp)
                source_hash = source_hashes.get((key, f))
                if source_hash and dest_hash == source_hash:
                    print(f"  [{key}] {f}: OK")
                elif source_hash:
                    print(f"  [{key}] {f}: MISMATCH! source={source_hash[:16]} dest={dest_hash[:16]}")
                    all_ok = False
                else:
                    print(f"  [{key}] {f}: no source hash to compare")

        if all_ok:
            print("\n  ALL CHECKSUMS VERIFIED [OK]")
        else:
            print("\n  WARNING: Some checksums did not match!")

    # ── Step 10: Summary ──
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    print("\nSource -> Destination mapping:")
    for key, dirname in found.items():
        cfg = SNAPSHOT_MAP[key]
        print(f"  {dirname} -> {cfg['dest']}/")

    print("\nObject counts per snapshot:")
    for key, cfg in SNAPSHOT_MAP.items():
        m = manifests.get(key, {})
        total = m.get("counts", {}).get("total", "?")
        collector = m.get("collection", {}).get("collector_account", "?")
        print(f"  {cfg['dest']}: {total} objects | collector: {collector}")

    print("\nMachine availability per snapshot:")
    for key, cfg in SNAPSHOT_MAP.items():
        m = manifests.get(key, {})
        avail = m.get("availability", {})
        online = avail.get("expected_or_observed_online", [])
        offline = avail.get("observed_offline", [])
        print(f"  {cfg['dest']}:")
        print(f"    Online:  {', '.join(online) if online else 'none'}")
        print(f"    Offline: {', '.join(offline) if offline else 'none'}")

    print("\nQuality warnings:")
    for key, cfg in SNAPSHOT_MAP.items():
        m = manifests.get(key, {})
        limitations = m.get("limitations", [])
        for w in limitations:
            print(f"  [{cfg['dest']}] {w}")

    b0_collector = manifests.get("B0", {}).get("collection", {}).get("collector_account", "")
    p1_collector = manifests.get("P1", {}).get("collection", {}).get("collector_account", "")
    if b0_collector != p1_collector:
        print(f"  [V3_LOCAL_ADMIN] Collector account ({p1_collector}) differs from baseline ({b0_collector})")

    k1_offline = manifests.get("K1", {}).get("availability", {}).get("observed_offline", [])
    if any("WIN02" in m for m in k1_offline):
        print(f"  [V2_KERBEROAST] WIN02 was offline -> AdminTo data may be incomplete")

    for key, cfg in SNAPSHOT_MAP.items():
        comp = manifests.get(key, {}).get("collection", {}).get("completeness", "")
        if comp == "not_reviewed":
            print(f"  [{cfg['dest']}] DataCompleteness is 'Not yet reviewed'")

    print("\nNOT done (intentionally):")
    print("  - A2 data not created")
    print("  - A3 combined data not created")
    print("  - Pass-the-Hash not verified")
    print("  - RL action model not modified")
    print("  - Reward function not modified")
    print("  - Source data in source/lab_original/ not deleted")

    if args.dry_run:
        print("\n[DRY RUN] No files were written.")


if __name__ == "__main__":
    main()
