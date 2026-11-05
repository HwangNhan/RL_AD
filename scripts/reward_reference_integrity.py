"""Integrity snapshot for the reward_reference_v1 work (read-only).

    python scripts/reward_reference_integrity.py <out.json>

1. Every (file path, SHA-256) pair recorded on one line in configs/**/*.yaml|json and outputs/review3/training/*.yaml is
   re-hashed and compared (missing files and mismatches are listed, nothing is re-recorded).
2. SHA-256 of the files this work must not change: default env/risk configs, datasets, R3 frozen configs and tuning results.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAIR = re.compile(r"""['"]?((?:src|configs|scripts|datasets|outputs|tests)/[\w./-]+\.\w+)['"]?\s*[:,]\s*(?:\{[^}]*?sha256['"]?\s*:\s*)?['"]?([0-9a-f]{64})""")
WATCHED = ['configs/v2_2.yaml', 'configs/v2_2_action_risk.yaml', 'configs/r3_action_risk.yaml', 'datasets/ad_r3.jsonl',
           'datasets/ad_r3_params.json', 'src/rladpath/rewards.py', 'src/rladpath/env/security_aware_env.py',
           'src/rladpath/experiment_v2/env_v3.py', 'src/rladpath/experiment_v2/v22.py', 'src/rladpath/training/q_trainer.py',
           'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/experiment_v2/pilot_v22.py',
           'outputs/review3/training/frozen_config_r3.yaml', 'outputs/review3/training/frozen_config_r3_v3.yaml',
           'outputs/review3/training/tuning_plan_v2.yaml', 'outputs/review3/training/tuning_plan_v3.yaml',
           'outputs/review3/training/tuning_v2/runs.jsonl', 'outputs/review3/training/tuning_v2/tasks.jsonl',
           'outputs/review3/training/selection_v3.json']


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(out):
    sources = sorted(p for p in (ROOT / 'configs').rglob('*') if p.suffix in ('.yaml', '.yml', '.json'))
    sources += sorted((ROOT / 'outputs/review3/training').glob('*.yaml'))
    checked, mismatched, missing = 0, [], []
    for source in sources:
        if 'archive' in source.parts:
            continue  # archived mappings record historical bytes on purpose
        for number, line in enumerate(source.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            for path, digest in PAIR.findall(line):
                target = ROOT / path
                record = {'recorded_in': f'{source.relative_to(ROOT).as_posix()}:{number}', 'path': path}
                if not target.is_file():
                    missing.append(record)
                    continue
                checked += 1
                actual = sha256(target)
                if actual != digest:
                    mismatched.append({**record, 'recorded': digest, 'actual': actual})
    watched = {p: (sha256(ROOT / p) if (ROOT / p).is_file() else None) for p in WATCHED}
    result = {'recorded_pairs_checked': checked, 'mismatched': mismatched, 'missing_files': missing, 'watched_sha256': watched}
    Path(out).write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps({'checked': checked, 'mismatched': len(mismatched), 'missing': len(missing)}))


if __name__ == '__main__':
    main(sys.argv[1])
