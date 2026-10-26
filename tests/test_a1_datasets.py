#!/usr/bin/env python3
"""
Test that the dataset loader can successfully load all four A1 snapshots.
Validates file counts, object counts, and no cross-contamination with A2/A3.
"""

import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'src'))

from rladpath.data.dataset_loader import load_dataset

# The loader only loads 7 types (not sites/siteservers).
# The manifest total (344) includes sites + siteservers.
# Loader-visible total = manifest_total - sites_count - siteservers_count.
# For B0/V1/V2: 344 - 1 (site) - 1 (siteserver) = 342
# For V3: 348 - 1 - 1 = 346
SNAPSHOTS = {
    "B0_BASELINE": {"expected_loader_total": 342, "expected_manifest_total": 344},
    "V1_ASREP": {"expected_loader_total": 342, "expected_manifest_total": 344},
    "V2_KERBEROAST": {"expected_loader_total": 342, "expected_manifest_total": 344},
    "V3_LOCAL_ADMIN": {"expected_loader_total": 346, "expected_manifest_total": 348},
}

LOADER_TYPES = ["users", "groups", "computers", "domains", "gpos", "ous", "containers"]

def test_loader():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    a1_dir = os.path.join(repo_root, "datasets", "A1")
    
    for snapshot_name, expected in SNAPSHOTS.items():
        json_dir = os.path.join(a1_dir, snapshot_name, "json")
        assert os.path.isdir(json_dir), f"Directory {json_dir} does not exist"
        
        json_files = [f for f in os.listdir(json_dir) if f.endswith(".json") and f != "manifest.json"]
        assert len(json_files) == 9, f"Expected 9 JSON files for {snapshot_name}, found {len(json_files)}"
            
        all_types = LOADER_TYPES + ["sites", "siteservers"]
        type_counts = {}
        for f in json_files:
            for t in all_types:
                if f.endswith(f"_{t}.json"):
                    type_counts[t] = type_counts.get(t, 0) + 1
        
        duplicates = {t: c for t, c in type_counts.items() if c > 1}
        assert not duplicates, f"Duplicate types found in {snapshot_name}: {duplicates}"
        
        data = load_dataset(json_dir)
        total = sum(len(data.get(t, [])) for t in LOADER_TYPES)
        assert total == expected["expected_loader_total"], f"Loader object count = {total} (expected {expected['expected_loader_total']}) for {snapshot_name}"

    for stage in ["A2", "A3"]:
        stage_dir = os.path.join(repo_root, "datasets", stage)
        if os.path.isdir(stage_dir):
            a1_json_count = 0
            for root, dirs, files in os.walk(stage_dir):
                for f in files:
                    if f.endswith(".json") and ("check-01" in f or "BloodHound" in f):
                        a1_json_count += 1
            assert a1_json_count == 0, f"{stage} contains {a1_json_count} A1-origin JSON files"
    
    datasets_dir = os.path.join(repo_root, "datasets")
    output_extensions = [".graphml", ".pkl", ".npy"]
    found_outputs = []
    for root, dirs, files in os.walk(datasets_dir):
        if "fixtures" in root: continue
        for f in files:
            if any(f.endswith(ext) for ext in output_extensions):
                found_outputs.append(os.path.join(root, f))
    
    assert not found_outputs, f"Found output files in datasets/: {found_outputs}"

if __name__ == "__main__":
    test_loader()

