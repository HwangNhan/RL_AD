"""Integrity snapshot for the reward-sensitivity check: sha256 of every existing Goal A V4 evidence file and every locked
source/config file, taken before and after the runs. The new output folder itself is excluded.

usage: python scripts/r3_probes/v4_reward_sensitivity_integrity.py before|after
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_reward_sensitivity_v1'
TREES = [p for p in sorted((ROOT / 'outputs/review3').glob('rl_goal_a_v4*')) if p.is_dir() and p != OUT and p.name != 'rl_goal_a_v4_gpo_final']
TREES += [ROOT / 'src/rladpath/env', ROOT / 'src/rladpath/training', ROOT / 'configs']


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def snapshot():
    files = {}
    for tree in TREES:
        for p in sorted(tree.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and p.name != 'runner.lock':
                files[p.relative_to(ROOT).as_posix()] = digest(p)
    return files


def main(stage):
    OUT.mkdir(parents=True, exist_ok=True)
    snap = snapshot()
    record = {'stage': stage, 'taken_utc': datetime.now(timezone.utc).isoformat(), 'trees': [t.relative_to(ROOT).as_posix() for t in TREES],
              'file_count': len(snap), 'files': snap}
    (OUT / f'integrity_{stage}.json').write_text(json.dumps(record, indent=1), encoding='utf-8')
    print(stage, len(snap), 'files')
    if stage == 'after':
        before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))['files']
        changed = sorted(k for k in before.keys() & snap.keys() if before[k] != snap[k])
        removed = sorted(before.keys() - snap.keys())
        added = sorted(snap.keys() - before.keys())
        report = {'changed': changed, 'removed': removed, 'added': added, 'differences': len(changed) + len(removed) + len(added)}
        (OUT / 'integrity_diff.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
        print(json.dumps(report, indent=1))
        if report['differences']:
            raise SystemExit(1)


if __name__ == '__main__':
    main(sys.argv[1])
