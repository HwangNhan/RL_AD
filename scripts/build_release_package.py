"""Builds or checks the source + evidence package. `outputs/` is ignored by Git, so evidence travels by an explicit allowlist, not by luck.

    python scripts/build_release_package.py allowlist          write RELEASE_FILE_ALLOWLIST.txt from Git's file list and the evidence manifests
    python scripts/build_release_package.py zip OUTPUT.zip     build a package holding exactly the allowlist (refused if any file is missing)
    python scripts/build_release_package.py check OUTPUT.zip   extract to a temp folder and verify the package from inside

Not packaged because it is rebuilt: frontend/node_modules, frontend/dist, Python caches. Rebuild with:
    python -m pip install -r requirements-dev.txt
    npm ci --prefix frontend
No file is deleted and no locked file is changed by this script.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
ALLOWLIST = OUT / 'RELEASE_FILE_ALLOWLIST.txt'
EVIDENCE_MANIFESTS = {'outputs/review3/rl_training_dashboard_v1/TRAINING_DASHBOARD_EVIDENCE_MANIFEST.json': 'files', 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json': 'files', 'outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json': 'figures'}
OFFICIAL = ['outputs/review3/rl_final_completion_v1/' + n for n in ('plan.yaml', 'RESULTS_MANIFEST.json', 'reproduction_summary.json', 'TRAINING_RUNS.jsonl.gz', 'TRAINING_HISTORY.csv', 'FINAL_METRICS.csv', 'GROUP_SUMMARY.csv', 'CHOKE_RESULTS.csv', 'RL_STRENGTHS.csv', 'FULL_COMPARISON.csv', 'SEMANTIC_ERRATA.md', 'FINAL_HANDOFF.md', 'GOAL_SEMANTICS_DECISION.md', 'MODEL_VERSION_DIFF.md', 'MEASUREMENT_PROTOCOL.md', 'REPRODUCIBILITY_REPORT.md', 'PRE_FLIGHT.md', 'ISSUE_MATRIX.csv', 'FIX_REPORT.md', 'TEST_REPORT.md', 'CACHE_ISOLATION_REPORT.md', 'E2E_REPORT.md', 'integrity_before.json', 'runner_app_diff.json', 'runner_app_diff_registration.json', 'e2e_checks.json', 'ui_official_checks.json', 'goal_audit.json', 'full_suite_failing_ids.txt')]
SETUP_FILES = ['outputs/reward_reference_v2_grounded/plan_pilot_v1.yaml', 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml', 'outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json']
REFUSED_PARTS = {'node_modules', '__pycache__', '.pytest_cache', '.runtime', 'dist', 'A3'}


def git_files():
    out = subprocess.run(['git', '-c', 'safe.directory=*', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout
    return [line.strip().strip('"') for line in out.splitlines() if line.strip()]


def wanted():
    files = set()
    for rel in git_files():
        path = PurePosixPath(rel)
        if rel.startswith(('src/', 'frontend/src/', 'tests/', 'configs/grounded', 'configs/reward_profile', 'schemas/', 'scripts/')) or (len(path.parts) == 1 and path.suffix in ('.py', '.txt', '.md', '.ini')) or (rel.startswith('frontend/') and len(path.parts) == 2):
            files.add(rel)
    for rel, key in EVIDENCE_MANIFESTS.items():
        files.add(rel)
        body = json.loads((ROOT / rel).read_text(encoding='utf-8'))
        rows = body[key] if isinstance(body.get(key), list) else []
        files.update(row['path'] for row in rows)
    for row in json.loads((ROOT / 'outputs/review3/rl_training_dashboard_v1/TRAINING_DASHBOARD_EVIDENCE_MANIFEST.json').read_text(encoding='utf-8'))['files']:
        files.add(row['path'])
    files.update(SETUP_FILES)
    files.update(OFFICIAL)
    return sorted(f for f in files if not REFUSED_PARTS & set(PurePosixPath(f).parts) and not PurePosixPath(f).name.startswith('~$'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def allowlist():
    files = wanted()
    ALLOWLIST.write_text('\n'.join(files) + '\n', encoding='utf-8')
    missing = [f for f in files if not (ROOT / f).is_file()]
    print(len(files), 'files;', len(missing), 'missing', missing[:8])


def build(target):
    files = ALLOWLIST.read_text(encoding='utf-8').splitlines()
    missing = [f for f in files if not (ROOT / f).is_file()]
    if missing:
        raise SystemExit(f'refused: {len(missing)} allowlisted files are missing, first: {missing[:5]}')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as package:
        for rel in files:
            package.write(ROOT / rel, rel)
    print(len(files), 'files', Path(target).stat().st_size, 'bytes')


def check(target):
    with tempfile.TemporaryDirectory(prefix='rlp') as temp, zipfile.ZipFile(target) as package:
        package.extractall(temp)
        code = "import json,sys,hashlib;sys.path.insert(0,'src');from rladpath.api import rl_training_evidence_api as a;e=a._evidence();print(json.dumps({'evidence_files':e['stamp']['fileCount'],'q_runs':len(e['runRows'])}));from rladpath.experiment_v2 import grounded_release_lock as l;l.verify_config();print('release lock ok');from rladpath.api import rl_final_completion_api as c;r=c.load_results();print('official results',len(r['wins']),len(r['comparison']),r['run'])"
        result = subprocess.run([sys.executable, '-c', code], cwd=temp, capture_output=True, text=True, encoding='utf-8', env={'PYTHONDONTWRITEBYTECODE': '1', 'PATH': __import__('os').environ['PATH'], 'SYSTEMROOT': __import__('os').environ.get('SYSTEMROOT', ''), 'PYTHONIOENCODING': 'utf-8'}, check=False)
        print(result.stdout[-500:], result.stderr[-800:])
        different = [n for n in package.namelist() if sha(Path(temp) / n) != sha(ROOT / n)]
        print('files differing from the workspace:', len(different), different[:5])
        raise SystemExit(result.returncode or (1 if different else 0))


if __name__ == '__main__':
    {'allowlist': lambda: allowlist(), 'zip': lambda: build(sys.argv[2]), 'check': lambda: check(sys.argv[2])}[sys.argv[1]]()
