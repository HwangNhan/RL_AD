"""Workspace cleanup v1: snapshot protected SHAs, archive V3-experimental + scratch, then report. Delete is done by the caller.

Stages:
  snapshot   -> integrity_before.json (protected evidence SHA + git HEAD) and protected_paths.txt
  archive     -> goal_a_v3_experimental_archive.zip (+ archived_files_manifest.csv), verify it extracts, print OK
  verify-after-> integrity_after.json and compare to before; prints CHANGED or UNCHANGED
Reads only; the only writes are the cleanup folder files and the archive zip. Never touches .git.
"""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/workspace_cleanup_v1'
ARCHIVE_DIR = ROOT / 'outputs/review3/archive'
ARCHIVE = ARCHIVE_DIR / 'goal_a_v3_experimental_archive.zip'

# Official evidence that must be byte-identical after cleanup (Goal A v2 + locks + canonical v3 spec + dataset).
PROTECTED_DIRS = [
    'outputs/review3/rl_final_completion_v1', 'outputs/review3/proposal_alignment_final_v1',
    'outputs/reward_reference_v2_grounded/final_evaluation_v1', 'outputs/reward_reference_v2_grounded/baseline_alignment_v1',
    'outputs/review3/rl_final_integration_v1', 'outputs/review3/final_delivery_v1', 'outputs/review3/final_delivery_v2',
    'outputs/review3/final_submission_v1', 'outputs/review3/rl_goal_a_model_completion_v1',
    'outputs/review3/rl_goal_a_action_model_v3_final', 'outputs/review3/rl_training_dashboard_v1',
    'outputs/review3/choke_semantics_alignment_v1', 'outputs/review3/final_training_evidence_v1',
    'outputs/review3/grounded_release_confirmation_v1', 'outputs/review3/grounded_release_hardening_v1',
    'outputs/review3/capstone_finalization_goal_a_v1',
]
PROTECTED_FILES = ['datasets/ad_r3.jsonl', 'datasets/ad_r3_params.json', 'datasets/README.md', 'datasets/PROVENANCE.md']

# V3-experimental result folders (not read by the running app: only scripts/ reference them). Archived then deleted.
ARCHIVE_DIRS = [
    'outputs/review3/rl_goal_a_v3_memory', 'outputs/review3/rl_goal_a_v3_memory_v2', 'outputs/review3/p3_minimal_handoff',
    'outputs/review3/rl_goal_a_v3_code_completion', 'outputs/review3/rl_goal_a_v3_worker_diagnosis_v1',
    'outputs/review3/rl_goal_a_v3_final_completion_v1', 'outputs/review3/rl_goal_a_v3_solver_patch_v1',
    'outputs/review3/rl_goal_a_v3_final', 'outputs/review3/rl_goal_a_v3_runs', 'tmp',
]


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def git(*a):
    return subprocess.run(['git', '-c', 'safe.directory=*', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()


def walk(rel):
    base = ROOT / rel
    if base.is_file():
        yield rel, base
        return
    for p in sorted(base.rglob('*')):
        if p.is_file() and not p.is_symlink():
            yield p.relative_to(ROOT).as_posix(), p


def protected_map():
    out = {}
    for rel in PROTECTED_DIRS + PROTECTED_FILES:
        if (ROOT / rel).exists():
            for r, p in walk(rel):
                out[r] = sha(p)
    return out


def snapshot(stage):
    OUT.mkdir(parents=True, exist_ok=True)
    body = {'stage': stage, 'taken': datetime.now().astimezone().isoformat(timespec='seconds'),
            'head': git('rev-parse', 'HEAD'), 'branch': git('rev-parse', '--abbrev-ref', 'HEAD'), 'files': protected_map()}
    (OUT / f'integrity_{stage}.json').write_text(json.dumps(body, indent=1), encoding='utf-8')
    print(stage, 'protected files:', len(body['files']), 'head', body['head'][:8])
    if stage == 'before':
        (OUT / 'protected_paths.txt').write_text('\n'.join(PROTECTED_DIRS + PROTECTED_FILES) + '\n', encoding='utf-8')


def verify_after():
    before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
    now = protected_map()
    changed = sorted(k for k in before['files'] if now.get(k) != before['files'][k])
    missing = sorted(k for k in before['files'] if k not in now)
    body = {'stage': 'after', 'taken': datetime.now().astimezone().isoformat(timespec='seconds'), 'head': git('rev-parse', 'HEAD'),
            'files_compared': len(before['files']), 'changed': changed, 'missing': missing,
            'head_unchanged': before['head'] == git('rev-parse', 'HEAD')}
    (OUT / 'integrity_after.json').write_text(json.dumps(body, indent=1), encoding='utf-8')
    print('CHANGED' if changed or missing else 'UNCHANGED', 'changed', len(changed), 'missing', len(missing))


def archive():
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    rows = [('archived_path', 'bytes', 'sha256')]
    present = [d for d in ARCHIVE_DIRS if (ROOT / d).exists()]
    with zipfile.ZipFile(ARCHIVE, 'w', zipfile.ZIP_DEFLATED) as z:
        for d in present:
            for rel, p in walk(d):
                z.write(p, rel)
                rows.append((rel, str(p.stat().st_size), sha(p)))
    # verify: every entry re-hashes equal after extraction
    tmpdir = OUT / '_verify_extract'
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)
    tmpdir.mkdir()
    bad = []
    with zipfile.ZipFile(ARCHIVE) as z:
        z.extractall(tmpdir)
        want = {r[0]: r[2] for r in rows[1:]}
        for rel, want_sha in want.items():
            ep = tmpdir / rel
            if not ep.exists() or sha(ep) != want_sha:
                bad.append(rel)
    shutil.rmtree(tmpdir, ignore_errors=True)
    with open(OUT / 'archived_files_manifest.csv', 'w', encoding='utf-8', newline='') as f:
        import csv
        csv.writer(f).writerows(rows)
    meta = {'archive': ARCHIVE.relative_to(ROOT).as_posix(), 'archive_sha256': sha(ARCHIVE), 'archive_bytes': ARCHIVE.stat().st_size,
            'folders': present, 'file_count': len(rows) - 1, 'verify_mismatches': bad}
    (OUT / 'archive_meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    print('archived', len(rows) - 1, 'files,', round(ARCHIVE.stat().st_size / 1048576, 1), 'MB, verify_bad', len(bad))
    if bad:
        raise SystemExit('ARCHIVE VERIFY FAILED: ' + ', '.join(bad[:5]))


if __name__ == '__main__':
    {'snapshot': lambda: snapshot('before'), 'archive': archive, 'verify-after': verify_after}[sys.argv[1]]()
