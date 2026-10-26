"""Exactly N pre-declared, sequential auto-analysis runs through a running API; every run is recorded.

    python scripts/live_performance_runs.py BASE DATASET_ID DATA_ROOT OUT_JSON N

Stops at the first integrity or correctness failure. Never starts an extra run.
"""
import hashlib
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ['configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml', 'outputs/v2_2/V2_2_VERDICT.json',
           'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json',
           'outputs/a3_real_v2/evidence_registry.json', 'outputs/review2_release/current.json',
           'src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/experiment_v2/v22.py',
           'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/data/snapshot_importer.py',
           'src/rladpath/api/intake.py']


def hashes():
    return {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in TRACKED}


def cpu_load():
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command',
                              '(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average'],
                             capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def call(base, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(base + path, data=data, method='GET' if payload is None else 'POST',
                                     headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b'{}')


def one_run(base, dataset_id, data_root, index):
    load_before = cpu_load()
    status, started = call(base, '/api/analysis/auto', {'datasetId': dataset_id})
    if status != 202:
        return {'run': index, 'admission_status': status, 'body': started, 'ok': False}
    run_id = started['runId']
    began = time.monotonic()
    stages, record = [], None
    while time.monotonic() - began < 1000:
        _, record = call(base, f'/api/analysis/{run_id}')
        stage = record.get('phase')
        if not stages or stages[-1] != stage:
            stages.append(stage)
        if record.get('status') in ('completed', 'failed', 'interrupted'):
            break
        time.sleep(5)
    wall = round(time.monotonic() - began, 1)
    directory = Path(data_root) / 'outputs' / 'analysis_runs' / run_id
    timings = json.loads((directory / 'timings.json').read_text(encoding='utf-8')) if (directory / 'timings.json').is_file() else None
    row = {'run': index, 'run_id': run_id, 'status': record.get('status'), 'error': record.get('error'),
           'wall_seconds_observed': wall, 'cpu_load_percent_at_start': load_before,
           'cpu_load_percent_at_end': cpu_load(), 'stages_seen': stages, 'timings': timings}
    if record.get('status') == 'completed':
        _, result = call(base, f'/api/analysis/{run_id}/result')
        selected = (result.get('task_selection') or {}).get('selected') or {}
        q = (result.get('methods') or {}).get('q_learning') or {}
        row.update(
            analysis_level=result.get('analysis_level'), comparison_status=result.get('comparison_status'),
            selected_task={k: selected.get(k) for k in ('entry_name', 'target_name', 'target_security_class',
                                                        'goal_mode', 'horizon', 'route_count', 'adaptive_gate_pass')},
            selector_outcome=(result.get('task_selection') or {}).get('outcome'),
            selector_stop_reason=(result.get('task_selection') or {}).get('stop_reason'),
            graph_sha256=(result.get('graph_provenance') or {}).get('graph_sha256'),
            choke_labels=sorted((c['identity'].get('key'), c['label']) for c in result.get('choke_points') or []),
            routes=len(result.get('routes') or []), q_over_dp=q.get('qOverDp'),
            win_tie_loss=result.get('win_tie_loss'),
            replay_valid={k: v.get('replay_valid') for k, v in (result.get('methods') or {}).items()},
            training=(result.get('training_summary') or {}).get('trained'))
    return row


def main(base, dataset_id, data_root, out, count):
    report = {'base': base, 'dataset_id': dataset_id, 'declared_runs': int(count), 'runs': []}
    baseline = hashes()
    report['protected_hashes_before'] = baseline
    for index in range(1, int(count) + 1):
        row = one_run(base, dataset_id, data_root, index)
        row['protected_hashes_unchanged'] = hashes() == baseline
        report['runs'].append(row)
        Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
        brief = {k: row.get(k) for k in ('run', 'run_id', 'status', 'analysis_level', 'wall_seconds_observed',
                                          'q_over_dp', 'protected_hashes_unchanged')}
        brief['selected'] = (row.get('selected_task') or {}).get('target_name')
        brief['total_s'] = (row.get('timings') or {}).get('total_seconds')
        print(json.dumps(brief, ensure_ascii=False), flush=True)
        if not row['protected_hashes_unchanged']:
            report['stopped'] = 'protected hash changed'
            break
        if row.get('status') == 'completed' and row.get('analysis_level') is None:
            report['stopped'] = 'unreadable result'
            break
    Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:6]))
