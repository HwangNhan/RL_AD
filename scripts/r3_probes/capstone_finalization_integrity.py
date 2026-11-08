"""SHA-256 snapshot for capstone_finalization_goal_a_v1. Reads only, apart from writing its own JSON file.

    python scripts/r3_probes/capstone_finalization_integrity.py before|after

Protected: every folder and file of the previous integrity probes, both result folders (goal B and goal A),
plus a separate snapshot of the source tree so the after-stage can list each source file this stage changed.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rl_final_integrity as base  # noqa: E402

ROOT = base.ROOT
GOAL_A = ROOT / 'outputs/review3/proposal_alignment_final_v1'
OUT = ROOT / 'outputs/review3/capstone_finalization_goal_a_v1'
FOLDERS = [*base.FOLDERS, 'outputs/review3/rl_final_completion_v1', 'outputs/review3/proposal_alignment_final_v1',
           'outputs/review3/final_delivery_v1', 'outputs/review3/final_delivery_v2', 'outputs/review3/final_training_evidence_v1']
FILES = [*base.FILES, 'scripts/rl_final_completion_runner.py', 'scripts/rl_final_completion_report.py',
         'scripts/proposal_alignment_runner.py', 'scripts/proposal_alignment_report.py', 'src/rladpath/env/goal_domain_admin_v1.py']
SOURCE_ROOTS = ['src', 'frontend/src', 'scripts', 'tests', 'configs']
SOURCE_FILES = ['run_app.py', 'README.md', 'pyproject.toml', 'frontend/package.json', 'frontend/vite.config.ts']
SKIP_PARTS = {'__pycache__', 'node_modules', '.pytest_cache'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def walk(folder):
    for path in sorted((ROOT / folder).rglob('*')):
        if path.is_file() and not path.is_symlink() and not path.name.startswith('~$') and not SKIP_PARTS & set(path.parts):
            yield path.relative_to(ROOT).as_posix(), path


def evidence():
    out = {rel: sha(ROOT / rel) for rel in FILES}
    for folder in FOLDERS:
        out.update({rel: sha(p) for rel, p in walk(folder)})
    return out


def source():
    out = {rel: sha(ROOT / rel) for rel in SOURCE_FILES if (ROOT / rel).is_file()}
    for folder in SOURCE_ROOTS:
        out.update({rel: sha(p) for rel, p in walk(folder)})
    return out


def manifest_check():
    m = json.loads((GOAL_A / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))
    bad = [name for name, h in m['files'].items() if sha(GOAL_A / name) != h]
    return {'files': len(m['files']), 'matching': len(m['files']) - len(bad), 'mismatched': bad}


def row_check():
    rows = sorted((GOAL_A / 'run_rows').glob('full_*.json'))
    bad = []
    for r in rows:
        marker = r.with_suffix('.sha256')
        if not marker.is_file() or marker.read_text(encoding='utf-8').split()[0] != sha(r):
            bad.append(r.name)
    summary = json.loads((GOAL_A / 'run_summary.json').read_text(encoding='utf-8'))
    return {'full_rows': len(rows), 'marker_match': len(rows) - len(bad), 'mismatched': bad, 'summary_rows': summary['rows'],
            'summary_valid_rows': summary['valid_rows'], 'summary_q_runs': summary['q_runs'], 'summary_unique_run_ids': summary['unique_run_ids'],
            'invariant_violations': len(summary['invariant_violations']), 'complete': summary['complete']}


def main():
    stage = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    body = {'stage': stage, 'taken': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'head': base.git('rev-parse', 'HEAD').strip(),
            'git_status': base.git('status', '--short').splitlines(), 'results_manifest': manifest_check(), 'rows': row_check(),
            'files': evidence(), 'source': source()}
    if stage == 'after':
        before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
        changed = sorted(k for k, v in before['files'].items() if body['files'].get(k) != v)
        added = sorted(k for k in body['files'] if k not in before['files'])
        src_changed = sorted(k for k, v in before['source'].items() if body['source'].get(k) != v)
        src_added = sorted(k for k in body['source'] if k not in before['source'])
        body['comparison'] = {'evidence_files_compared': len(before['files']), 'evidence_changed_or_missing': changed, 'evidence_added': added,
                              'head_unchanged': before['head'] == body['head'], 'source_changed': src_changed, 'source_added': src_added}
        print(json.dumps(body['comparison'], ensure_ascii=False)[:3000])
    (OUT / f'integrity_{stage}.json').write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding='utf-8')
    print(stage, len(body['files']), 'evidence files', len(body['source']), 'source files', json.dumps(body['results_manifest']), json.dumps(body['rows']))


if __name__ == '__main__':
    main()
