"""Integrity snapshot for rl_goal_a_v3_slice_completion_v1 (before / after / compare). Read-only on everything it hashes.

usage: python scripts/r3_probes/goal_a_v3_slice_integrity.py snapshot OUT.json
       python scripts/r3_probes/goal_a_v3_slice_integrity.py compare BEFORE.json AFTER.json
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
TREES = ['src', 'tests', 'scripts', 'configs', 'datasets', 'outputs/review3', 'outputs/reward_reference_v1']
EXCLUDE = ('outputs/review3/rl_goal_a_v3_slice_completion_v1/',)
SKIP_PARTS = {'__pycache__', '.pytest_cache', 'worker_logs'}
SKIP_SUBSTR = ('_attempt', 'attempt_', 'repeat_attempt')
GROUPS = {
    'v3_source': 'src/rladpath/env/goal_a_v3/',
    'v2_and_shared_source': 'src/',
    'tests': 'tests/',
    'scripts': 'scripts/',
    'dataset': 'datasets/',
    'configs': 'configs/',
    'v3_spec': 'outputs/review3/rl_goal_a_action_model_v3_final/',
    'v3_evidence': 'outputs/review3/rl_goal_a_v3_',
    'v2_goal_a_results': ('outputs/review3/proposal_alignment_final_v1/', 'outputs/review3/rl_final_completion_v1/',
                          'outputs/review3/rl_goal_a_model_completion_v1/', 'outputs/review3/capstone_finalization_goal_a_v1/',
                          'outputs/review3/choke_semantics_alignment_v1/', 'outputs/reward_reference_v1/'),
}


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def group_of(rel):
    for name in ('v3_source', 'v3_spec', 'v3_evidence', 'v2_goal_a_results', 'tests', 'scripts', 'dataset', 'configs', 'v2_and_shared_source'):
        prefixes = GROUPS[name] if isinstance(GROUPS[name], tuple) else (GROUPS[name],)
        if rel.startswith(prefixes):
            return name
    return 'other_outputs'


def snapshot():
    files = {}
    for tree in TREES:
        for path in sorted((ROOT / tree).rglob('*')):
            if not path.is_file() or SKIP_PARTS & set(path.parts):
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith(EXCLUDE) or any(s in rel for s in SKIP_SUBSTR):
                continue
            files[rel] = sha(path)
    head = subprocess.run(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    counts = {}
    for rel in files:
        counts[group_of(rel)] = counts.get(group_of(rel), 0) + 1
    return {'schema': 'goal-a-v3-slice-integrity-v1', 'git_head': head, 'trees': TREES, 'excluded': list(EXCLUDE),
            'file_count': len(files), 'group_counts': counts, 'files': files}


def compare(before, after):
    b, a = before['files'], after['files']
    changed = sorted(p for p in b.keys() & a.keys() if b[p] != a[p])
    added = sorted(a.keys() - b.keys())
    removed = sorted(b.keys() - a.keys())
    by_group = {}
    for kind, items in (('changed', changed), ('added', added), ('removed', removed)):
        for p in items:
            by_group.setdefault(group_of(p), {}).setdefault(kind, []).append(p)
    return {'head_before': before['git_head'], 'head_after': after['git_head'], 'head_unchanged': before['git_head'] == after['git_head'],
            'changed': changed, 'added': added, 'removed': removed, 'by_group': by_group}


if __name__ == '__main__':
    if sys.argv[1] == 'snapshot':
        out = Path(sys.argv[2])
        out.write_text(json.dumps(snapshot(), indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print('snapshot', out)
    elif sys.argv[1] == 'compare':
        result = compare(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')), json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')))
        print(json.dumps({k: v for k, v in result.items()}, indent=1))
