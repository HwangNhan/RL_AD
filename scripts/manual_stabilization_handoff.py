"""Assemble evidence from completed checks; does not execute any analysis or training."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'outputs/manual_parser_stabilization/20261027_implementation'
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.api import service


def read(name):return json.loads((AUDIT / name).read_text(encoding='utf-8'))
def write(name, data):
    (AUDIT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def main():
    before, after = read('integrity_before.json'), read('integrity_after.json')
    protected = [p for p in before if p.startswith(('configs/', 'outputs/'))]
    changed_protected = [p for p in protected if before[p] != after.get(p)]
    assert not changed_protected, changed_protected
    write('protected_integrity.json', {'files_checked': len(protected), 'changed': changed_protected,
        'scope': 'files captured in baseline: existing configs/amendments/legacy, V2.2/V2.3 excluding api_jobs, accessible uploads',
        'limitation': 'UP_14a7d507e0a54f2b/snapshot was inaccessible; historical api_jobs were inventoried for terminal state, not baseline-hashed'})
    git = ['git', '-c', f'safe.directory={ROOT.as_posix()}']
    changed = subprocess.check_output(git + ['diff', '--name-only'], cwd=ROOT, text=True).splitlines()
    added = subprocess.check_output(git + ['ls-files', '--others', '--exclude-standard'], cwd=ROOT, text=True).splitlines()
    write('changed_files.json', {'baseline_commit': '40c07a7d2c6cf8850f358570c84b72b1e7d1d316',
        'initial_tracked_worktree': 'clean', 'changed': changed, 'added': added,
        'current_sha256': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in changed + added}})
    passed = set()
    reports = []
    for name in ('backend_final.xml', 'backend_history.xml', 'backend_service_final.xml'):
        tree = ET.parse(AUDIT / name)
        cases = tree.findall('.//testcase')
        assert all(c.find('failure') is None and c.find('error') is None for c in cases)
        passed.update((c.get('classname'), c.get('name')) for c in cases if c.find('skipped') is None)
        reports.append({'file': name, 'passed': len(cases)})
    write('test_summary.json', {'backend_distinct_passed': len(passed), 'backend_final_reports': reports,
        'frontend': {'focused_passed': 65, 'files': 7, 'typecheck': 'passed', 'lint': 'passed', 'build': 'passed',
                     'warnings': ['jsdom canvas getContext unavailable', 'bundle chunk above 500 kB']},
        'compile_import': 'passed', 'source_fingerprint_guard': '52 passed (included in backend counts)',
        'a3_bundle_verifier': '130/130 verified', 'full_suite_run': False,
        'not_run': ['one real-training synthetic comparison test excluded to respect single-run training authorization',
                    'historical archive regression profile', 'full backend/frontend suites', 'interactive browser visual QA'],
        'red_evidence': {'parser': '5 failed, 1 passed before implementation',
                         'manual': '11 failed, 1 passed before implementation',
                         'frontend_manual': '4 failed, 1 passed before implementation',
                         'manual_log_open': '1 failed before fix'},
        'environment_issues': ['default .runtime/pytest access denied; all subsequent tests use distinct new audit temp directories',
                               'npm.ps1 blocked by PowerShell policy; standard npm.cmd executable used without changing policy'],
        'fixed_during_checks': ['admission no longer enforces timeout on a live worker; watchdog owns timeout',
                                'old inline UI tests now traverse real shared progress and result routes',
                                'descendant deadline test accounts for shortening operational caps, never extension']})
    acceptance = read('live_run_summary.json')
    result = acceptance['result']
    schema = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
    jsonschema.validate(result, schema)
    directory = ROOT / 'outputs/v2_2/api_jobs' / acceptance['runId']
    result_before = hashlib.sha256((directory / 'result.json').read_bytes()).hexdigest()
    status = service.unified_status(acceptance['runId'])
    history = next(r for r in service.unified_history(100)['runs'] if r['runId'] == acceptance['runId'])
    assert status['status'] == history['status'] == 'completed' and history['mode'] == 'manual'
    assert hashlib.sha256((directory / 'result.json').read_bytes()).hexdigest() == result_before
    write('acceptance_readback.json', {'status': status['status'], 'history': history,
        'result_schema': 'valid', 'result_sha256': result_before, 'readback_preserved_result': True,
        'all_method_replays_valid': all(m['replay_valid'] for m in result['methods'].values()),
        'q_over_dp': result['methods']['q_learning']['qOverDp'],
        'choke_labels': [c['label'] for c in result['choke_points']],
        'artifacts_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.iterdir() if p.is_file()}})
    write('remaining_issues.json', {'implementation_blockers': [], 'live_run_count': 1,
        'limitations': [
            'Graph loading, static Dijkstra, exact-profile evaluation, Reference construction and inner training loops remain non-cooperative; registered worker watchdog is the last bound (5-second supervision cadence).',
            'Only enumeration/counterfactual/gate and supported DP calls receive the absolute deadline; seed boundaries also check it. No algorithm or training hyperparameter changed.',
            'No new Group/Virtual entry or target-goal policy was introduced; manual form explicitly does not certify low privilege.',
            'Existing training_policy labels generic uploaded AD_SNAPSHOT as synthetic and permits training if gate passes; this label does not establish synthetic provenance. Policy was intentionally unchanged.',
            'Collection completeness remains pending_review; real-world success and Q-learning superiority outside this one modeled task are not established.',
            'Uncertain POST is not retried. Its session marker is cleared on opening a known manual run through progress/result. Cross-tab/server idempotency was not added.',
            'API restart during an active non-cooperative worker is not supported by a persistent process registry; do not restart with an active run. Expired untracked runs are durably reported interrupted, not killed by guessed PID.',
            'Unrelated inaccessible historical snapshot and archive-only tests were not verified; no permissions changed.',
            'No full suite or interactive browser visual QA performed.']})
    print(json.dumps({'backend_distinct_passed': len(passed), 'protected_files_unchanged': len(protected),
                      'run_id': acceptance['runId'], 'result_schema': 'valid', 'history': history['status']}))


if __name__ == '__main__':main()
