"""Scoped integrity snapshot for the structure-refactor maintenance task. Read-only.

Hashes the ACTIVE_CORE + OFFICIAL_V4_EVIDENCE sets (excludes regenerable caches / node_modules / worker logs).
usage: python -I scripts/r3_probes/structure_integrity.py snapshot OUT.json
       python -I scripts/r3_probes/structure_integrity.py compare BEFORE.json AFTER.json
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREES = ['src', 'scripts', 'tests', 'configs', 'schemas', 'datasets',
         'outputs/review3/rl_goal_a_v4_completion_v1', 'outputs/review3/rl_goal_a_v4_ui_amendment_v1']
ROOT_FILES = ['run_app.py', 'run_pipeline.py', 'generate_report.py', 'requirements.txt',
              'requirements-dev.txt', 'pytest.ini', 'README.md', '.gitignore', '.gitattributes']
SKIP_PARTS = {'__pycache__', '.pytest_cache', 'node_modules', 'worker_logs'}
SKIP_SUBSTR = ('_attempt', 'attempt_')


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as s:
        for b in iter(lambda: s.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def snapshot():
    files = {}
    for tree in TREES:
        base = ROOT / tree
        if not base.exists():
            continue
        for p in sorted(base.rglob('*')):
            if not p.is_file() or SKIP_PARTS & set(p.parts):
                continue
            rel = p.relative_to(ROOT).as_posix()
            if any(s in rel for s in SKIP_SUBSTR):
                continue
            files[rel] = sha(p)
    for rf in ROOT_FILES:
        if (ROOT / rf).is_file():
            files[rf] = sha(ROOT / rf)
    return {'schema': 'structure-refactor-integrity-v1', 'file_count': len(files), 'files': files}


def compare(b, a):
    bf, af = b['files'], a['files']
    changed = sorted(p for p in bf.keys() & af.keys() if bf[p] != af[p])
    removed = sorted(bf.keys() - af.keys())
    added = sorted(af.keys() - bf.keys())
    return {'changed': changed, 'removed': removed, 'added': added,
            'changed_n': len(changed), 'removed_n': len(removed), 'added_n': len(added),
            'protected_unchanged': not changed and not removed}


if __name__ == '__main__':
    if sys.argv[1] == 'snapshot':
        Path(sys.argv[2]).write_text(json.dumps(snapshot(), indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print('snapshot', sys.argv[2])
    else:
        r = compare(json.loads(Path(sys.argv[2]).read_text()), json.loads(Path(sys.argv[3]).read_text()))
        print(json.dumps(r, indent=1))
