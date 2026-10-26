#!/usr/bin/env python3
"""
generate_quality_report.py

Reads the A1 dataset registry and manifests, and outputs a summary dataset quality report.
"""

import os
import sys
import yaml
import json
import csv
from collections import OrderedDict
from pathlib import Path
from datetime import datetime, timezone
import uuid
import shutil
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from rladpath.data.quality import dataset_quality

def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    a1_dir = os.path.join(repo_root, "datasets", "A1")
    registry_path = os.path.join(a1_dir, "registry.yaml")
    
    if not os.path.exists(registry_path):
        print(f"ERROR: {registry_path} not found.")
        sys.exit(1)
        
    with open(registry_path, "r", encoding="utf-8") as f:
        registry = yaml.safe_load(f)
        
    report = {
        "schema_version": 2,
        "stage": registry.get("stage", "A1"),
        "snapshots": []
    }
    
    csv_rows = []
    
    for snap_name, snap_info in registry.get("snapshots", {}).items():
        manifest_path = os.path.join(a1_dir, snap_info.get('manifest', os.path.join(snap_name, 'manifest.yaml')))
        if not os.path.exists(manifest_path):
            print(f"WARNING: Manifest not found for {snap_name}")
            continue
            
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = yaml.safe_load(f)
            
        avail = manifest.get("availability", {})
        online_count = len(avail.get("expected_or_observed_online", []))
        offline_count = len(avail.get("observed_offline", []))
        
        limitations = manifest.get("limitations", [])
        warnings = snap_info.get("warnings", [])
        quality = dataset_quality(manifest)
        all_warnings = sorted(set(limitations + warnings + quality['limitations']))
        if quality['quality_status'] == 'biased_collection':
            all_warnings.insert(0, 'biased_collection: B0 versus V3 comparison is limited')
        
        snap_report = {
            "dataset_id": manifest.get("dataset_id"),
            "role": manifest.get("role"),
            "eligible_for_a3": manifest.get("eligible_for_a3"),
            "stage": manifest.get("stage"),
            "vulnerability": manifest.get("vulnerability"),
            "target": manifest.get("target"),
            "object_count": manifest.get("counts", {}).get("total", 0),
            "collector_account": manifest.get("collection", {}).get("collector_account"),
            "completeness": manifest.get("collection", {}).get("completeness"),
            "machines_online": online_count,
            "machines_offline": offline_count,
            "warnings": all_warnings
        }
        snap_report.update(quality)
        report["snapshots"].append(snap_report)
        
        csv_rows.append({
            "schema_version": 2,
            "DatasetID": snap_report["dataset_id"],
            "Role": snap_report["role"],
            "Vulnerability": snap_report["vulnerability"],
            "Target": snap_report["target"],
            "ObjectCount": snap_report["object_count"],
            "Collector": snap_report["collector_account"],
            "Online": snap_report["machines_online"],
            "Offline": snap_report["machines_offline"],
            "Warnings": "; ".join(all_warnings)
        })
        
    parent_dir = os.path.join(repo_root, "outputs", "A1")
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '_' + uuid.uuid4().hex[:8]
    out_dir = os.path.join(parent_dir, 'quality_reports', run_id)
    os.makedirs(out_dir, exist_ok=True)
    
    out_json = os.path.join(out_dir, "dataset_quality.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=4)
        
    out_csv = os.path.join(out_dir, "dataset_quality.csv")
    if csv_rows:
        keys = csv_rows[0].keys()
        with open(out_csv, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(csv_rows)
    shutil.copyfile(out_json, os.path.join(parent_dir, 'latest_dataset_quality.json'))
    if csv_rows:
        shutil.copyfile(out_csv, os.path.join(parent_dir, 'latest_dataset_quality.csv'))
            
    print(f"Generated quality report: {out_json}")
    print(f"Generated quality report: {out_csv}")

if __name__ == "__main__":
    main()
