"""grounded_release_confirmation_v1 integrity: same groups as grounded_hardening_integrity.py, written to this stage's folder,
with the hardening reports frozen too. python scripts/r3_probes/grounded_confirmation_integrity.py before|after"""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grounded_hardening_integrity as base  # noqa: E402

base.OUT = base.ROOT / 'outputs/review3/grounded_release_confirmation_v1'
FROZEN = (*base.FROZEN, 'hardening_reports')
SOURCE = (*base.SOURCE, 'release_tooling')


def snapshot():
    snap, manifest, smoke = base.snapshot()
    hardening = base.ROOT / 'outputs/review3/grounded_release_hardening_v1'
    snap['hardening_reports'] = {p: base.sha(p) for p in base.rels(hardening.rglob('*'))}
    snap['release_tooling'] = {p: base.sha(p) for p in ('.gitattributes', '.gitignore', 'frontend/package.json', 'frontend/package-lock.json', 'requirements.txt', 'requirements-dev.txt')}
    return snap, manifest, smoke


def main(mode):
    out = base.OUT
    out.mkdir(parents=True, exist_ok=True)
    snap, manifest, smoke = snapshot()
    now = time.strftime('%Y-%m-%d %H:%M:%S %z')
    flags = {'evidence_match_manifest': all(snap['evidence'][f['path']] == f['sha256'] for f in manifest['files']),
             'old_locked_match_records': all(snap['old_locked'][p] == h for p, h in smoke['locked_dependencies'].items())}
    if mode == 'before':
        (out / 'integrity_before.json').write_text(json.dumps({'taken': now, **flags, **snap}, indent=1, ensure_ascii=False), encoding='utf-8')
        print({g: len(v) for g, v in snap.items()}, flags)
        return 0 if all(flags.values()) else 1
    before = json.loads((out / 'integrity_before.json').read_text(encoding='utf-8'))
    result = {'taken': now, 'before_taken': before['taken'], **flags, 'groups': {}}
    for group in (*FROZEN, *SOURCE):
        changed = sorted(p for p in set(before[group]) | set(snap[group]) if before[group].get(p) != snap[group].get(p))
        result['groups'][group] = {'files': len(snap[group]), 'frozen': group in FROZEN, 'unchanged': not changed, 'changed': changed}
    result['all_frozen_unchanged'] = all(result['groups'][g]['unchanged'] for g in FROZEN)
    (out / 'integrity_after.json').write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding='utf-8')
    for g, r in result['groups'].items():
        print(g, r['files'], 'unchanged' if r['unchanged'] else r['changed'])
    print({k: result[k] for k in ('evidence_match_manifest', 'old_locked_match_records', 'all_frozen_unchanged')})
    return 0 if result['all_frozen_unchanged'] and all(flags.values()) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
