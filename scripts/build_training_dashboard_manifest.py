"""Write the evidence manifest of the RL Training Evidence Dashboard. This script only reads evidence; it trains nothing.

    python scripts/build_training_dashboard_manifest.py

It never overwrites: if the manifest exists it stops with exit code 1. After a first run, the printed SHA-256 is pinned by hand
in src/rladpath/api/rl_training_evidence_api.py (EXPECTED_MANIFEST_SHA256). Re-pinning is a deliberate, reviewed edit.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/review3/rl_training_dashboard_v1'
MANIFEST = OUT / 'TRAINING_DASHBOARD_EVIDENCE_MANIFEST.json'
PACK = 'outputs/review3/final_training_evidence_v1'
G = 'outputs/reward_reference_v2_grounded'
SCHEMA = 'rl-training-dashboard-evidence-v1'
KINDS = {'.csv': 'csv', '.json': 'json', '.jsonl': 'jsonl', '.gz': 'gzip_jsonl', '.yaml': 'yaml', '.md': 'markdown', '.docx': 'docx'}
PACK_FILES = ['RL_ADPath_Complete_Training_Evidence_EN.docx', 'FINAL_HYPERPARAMETERS.csv', 'TRAINING_PHASE_TIMELINE.csv', 'DEVELOPMENT_VARIANTS.csv',
              'LEARNING_CURVES.csv', 'FINAL_HOLDOUT_METRICS.csv', 'MANIFEST_GROUP_SEED_SUMMARY.csv', 'REPRODUCIBILITY_AUDIT.csv',
              'SOURCE_TRACEABILITY.csv', 'FINAL_TRAINING_AUDIT.md', 'integrity_report.json']
FOLDERS = {'pilot_v1': 'Development pilot', 'telemetry_v1': 'Development telemetry', 'td_repair_v1': 'TD repair variants', 'q_afterstate_v1': 'Afterstate variants',
           'root_cause_v1': 'Root-cause analysis', 'choke_remediation_v1': 'Choke remediation check', 'q_advantage_occupancy_v1': 'Advantage-occupancy ranking'}
SINGLE = {f'{G}/final_evaluation_v1/final_runs.jsonl.gz': 'Final holdout runs and Dyna-Q runs', f'{G}/final_evaluation_v1/FINAL_RL_REPORT.md': 'Final holdout report',
          f'{G}/final_evaluation_v1/plan.yaml': 'Final holdout plan', f'{G}/final_evaluation_v1/integrity_report.json': 'Final holdout integrity',
          f'{G}/baseline_alignment_v1/main_benchmark.csv': 'Traditional baseline comparison', f'{G}/baseline_alignment_v1/traditional_baseline_results.csv': 'Traditional baseline results',
          f'{G}/baseline_alignment_v1/rl_strengths_traditional.csv': 'Traditional baseline comparison', f'{G}/baseline_alignment_v1/limitations_traditional.csv': 'Traditional baseline comparison',
          f'{G}/plan_pilot_v1.yaml': 'Development pilot plan', 'configs/grounded_v2_c5_freeze.yaml': 'Final C5 configuration',
          'configs/reward_profile_rigaki_goel_v1.yaml': 'Final reward profile', 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json': 'Final evidence manifest'}


def main():
    if MANIFEST.exists():
        print(f'{MANIFEST.relative_to(ROOT).as_posix()} already exists; it is never overwritten.', file=sys.stderr)
        return 1
    origins = {f'{PACK}/{name}': 'Final training evidence pack' for name in PACK_FILES}
    for folder, origin in FOLDERS.items():
        for path in sorted((ROOT / G / folder).iterdir()):
            if path.is_file() and not path.is_symlink() and not path.name.startswith('~$'):
                origins[path.relative_to(ROOT).as_posix()] = origin
    origins.update(SINGLE)
    files = []
    for rel in sorted(origins):
        if 'A3' in rel.split('/'):
            raise SystemExit(f'Refusing a retired dataset path: {rel}')
        data = (ROOT / rel).read_bytes()
        files.append({'path': rel, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data), 'kind': KINDS[Path(rel).suffix.lower()], 'schemaVersion': SCHEMA, 'origin': origins[rel]})
    OUT.mkdir(parents=True, exist_ok=True)
    body = {'schemaVersion': SCHEMA, 'createdAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'files': files}
    data = (json.dumps(body, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    with open(MANIFEST, 'xb') as handle:
        handle.write(data)
    print(f'{len(files)} files; manifest SHA-256 {hashlib.sha256(data).hexdigest()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
