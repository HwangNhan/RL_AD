"""Create a NEW amendment revision for locked files whose current bytes no amendment covers yet.

    python scripts/build_amendment_revision.py <amendment_id> <prior_amendment_id>

The locked configs are never edited. The new amendment pairs each file's LOCKED hash with its CURRENT hash and
keeps the original (locked) bytes, copied from the prior amendment's legacy_sources. Prior amendments stay as they
are, so the failed candidate's evidence is untouched.
"""
import hashlib
import importlib.util
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.amendments import manifest_hash  # noqa: E402

SUMMARY = {
    'src/rladpath/experiment_v2/v22.py': ('screening budget: enumeration bounded by its operational cap AND the '
                                          'shared absolute deadline; the exact DP starts from what enumeration left '
                                          'over and records dp_budget_seconds. No gate threshold changed.'),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def locked_pairs():
    spec = importlib.util.spec_from_file_location('guard', ROOT / 'tests/test_label_task_deadline.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard.pairs()


def main(amendment_id, prior_id):
    target = ROOT / 'configs/amendments' / amendment_id
    prior = ROOT / 'configs/amendments' / prior_id
    by_path = {}
    for config, path, recorded in locked_pairs():
        by_path.setdefault(path, {}).setdefault(recorded, []).append(config)
    files, problems = [], []
    for path, recorded_map in sorted(by_path.items()):
        current = sha(ROOT / path)
        for recorded, configs in recorded_map.items():
            if recorded == current:
                continue  # still the locked bytes
            prior_manifest = yaml.safe_load((prior / 'amendment.yaml').read_text(encoding='utf-8'))
            covered = any(r['path'] == path and r['old_sha256'] == recorded and r['new_sha256'] == current
                          for r in prior_manifest['files'])
            if covered:
                continue  # the prior amendment already pairs these exact bytes
            source_legacy = prior / 'legacy_sources' / path
            if not source_legacy.is_file() or sha(source_legacy) != recorded:
                problems.append(f'{path}: no original bytes matching locked hash {recorded[:12]}')
                continue
            destination = target / 'legacy_sources' / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_legacy, destination)
            files.append({'path': path, 'old_sha256': recorded, 'new_sha256': current,
                          'legacy_copy': f'legacy_sources/{path}', 'locked_in': sorted(configs),
                          'change': SUMMARY.get(path, 'reliability change')})
    if problems:
        print('REFUSED:', *problems, sep='\n  ')
        return 1
    if not files:
        print('nothing to amend')
        return 0
    manifest = {
        'id': amendment_id, 'kind': 'reliability_amendment', 'supersedes_for_these_files': prior_id,
        'created_at': datetime.now(timezone.utc).isoformat(), 'scientific_change': False,
        'statement': ('Restores the pre-amendment operational screening budget (enumeration cap, exact-DP cap) and '
                      'makes the gate verdict tri-state. No change to the environment, learning algorithm, '
                      'hyperparameters, seeds, episodes, reward/risk, baselines, gate thresholds, minimal-path or '
                      'dependency definitions, historical artifacts/configs, UI or data.'),
        'files': files,
        'also_changed_unlocked': [{'path': p, 'sha256': sha(ROOT / p)} for p in
                                  ('src/rladpath/experiment_v2/auto_analysis.py',
                                   'src/rladpath/experiment_v2/auto_task_selection.py')],
    }
    manifest['manifest_sha256'] = manifest_hash(manifest)
    (target / 'amendment.yaml').write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True),
                                           encoding='utf-8')
    for row in files:
        print(f"{row['path']}: {row['old_sha256'][:12]} -> {row['new_sha256'][:12]}")
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
