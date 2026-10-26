"""Write configs/amendments/A1_reliability_v1/amendment.yaml from the actual tree. Locked configs are not touched.

    python scripts/build_amendment.py

Refuses to write if a changed locked file has no legacy copy matching its locked hash.
"""
import hashlib
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.amendments import manifest_hash  # noqa: E402

AMENDMENT = ROOT / 'configs/amendments/A1_reliability_v1'
ALSO_CHANGED_UNLOCKED = ['src/rladpath/experiment_v2/freeze_v22.py', 'src/rladpath/experiment_v2/v21_plan.py']
SUMMARY = {
    'src/rladpath/data/snapshot_importer.py': 'B1: commit_rename (bounded retry on WinError 5/32/33, never overwrites) '
                                              'and remove_owned (cleanup failure kept with the primary error)',
    'src/rladpath/api/intake.py': 'B1: staging -> final via commit_rename; registry publish stays the last step; '
                                  'cleanup failure attached to the primary error',
    'src/rladpath/evaluation/choke_point_ground_truth.py': 'B2: optional absolute deadline through raw search, '
                                                           'canonicalisation, subsequence minimality and counterfactual loop',
    'src/rladpath/experiment_v2/v22.py': 'B3 + deadline: audit_task22 accepts a complete, identity-matched '
                                         'enumeration and a shared absolute deadline',
    'src/rladpath/experiment_v2/qfreeze_v22.py': 'verifier: accepts an amendment-verified source, fail-closed',
    'src/rladpath/evaluation/choke_point_sealed.py': 'verifier: accepts an amendment-verified source, fail-closed',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def locked_pairs():
    spec = importlib.util.spec_from_file_location('guard', ROOT / 'tests/test_label_task_deadline.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard.pairs()


def main():
    by_path = {}
    for config, path, recorded in locked_pairs():
        by_path.setdefault(path, {}).setdefault(recorded, []).append(config)
    files, problems = [], []
    for path, recorded_map in sorted(by_path.items()):
        current = sha(ROOT / path)
        for recorded, configs in recorded_map.items():
            if recorded == current:
                continue
            legacy = AMENDMENT / 'legacy_sources' / path
            if not legacy.is_file() or sha(legacy) != recorded:
                problems.append(f'{path}: no legacy copy matching locked hash {recorded[:12]}')
                continue
            files.append({'path': path, 'old_sha256': recorded, 'new_sha256': current,
                          'legacy_copy': f'legacy_sources/{path}', 'locked_in': sorted(configs),
                          'change': SUMMARY.get(path, 'reliability/performance change')})
    if problems:
        print('REFUSED:', *problems, sep='\n  ')
        return 1
    manifest = {
        'id': 'A1_reliability_v1', 'kind': 'reliability_performance_amendment',
        'created_at': datetime.now(timezone.utc).isoformat(),
        'scientific_change': False,
        'statement': ('No change to Q-learning, Candidate C, reward, risk, transitions, baselines, gate thresholds, '
                      'minimal-path semantics or the choke-point definition. Locked configs and V2.2/V2.3 artifacts '
                      'are unchanged; they keep recording the original hashes, whose bytes are kept under legacy_sources.'),
        'files': files,
        'also_changed_unlocked': [{'path': p, 'sha256': sha(ROOT / p)} for p in ALSO_CHANGED_UNLOCKED],
    }
    manifest['manifest_sha256'] = manifest_hash(manifest)
    (AMENDMENT / 'amendment.yaml').write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True),
                                              encoding='utf-8')
    for row in files:
        print(f"{row['path']}: {row['old_sha256'][:12]} -> {row['new_sha256'][:12]}  ({len(row['locked_in'])} configs)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
