"""Live acceptance smoke for the fix90 round. Read-mostly: it starts analysis runs through the public API and
verifies the result, but never rebuilds an artifact, retunes anything or touches a frozen config.

Writes outputs/fix90_acceptance/<UTC_RUN_ID>/.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
BASE = 'http://127.0.0.1:8000'
ADSYNTH_ZIP = ROOT / 'outputs/v2_2/graphs/ext_seed2026102701/v22_ext_2026102701/converted/v22_ext_2026102701.zip'
A3_DATASET = 'A3_REAL_V2_ACL_ABUSE'
TRACKED = ['configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml',
           'outputs/v2_2/V2_2_VERDICT.json', 'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json',
           'outputs/a3_real_v2/evidence_registry.json', 'outputs/review2_release/current.json']


def sha(path):
    p = ROOT / path
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def hashes():
    return {rel: sha(rel) for rel in TRACKED}


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as response:
        return json.loads(response.read())


def post(path, payload=None, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(payload or {}).encode())
    head = headers or {'Content-Type': 'application/json'}
    request = urllib.request.Request(BASE + path, data=data, headers=head, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        body = error.read().decode()
        try:
            return error.code, json.loads(body)
        except ValueError:
            return error.code, {'raw': body[:400]}


def delete(path):
    request = urllib.request.Request(BASE + path, method='DELETE')
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, {'raw': error.read().decode()[:400]}


def follow(run_id, limit=1500):
    """Poll a run to completion, collecting every distinct progress fraction it published."""
    seen, record = [], None
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        record = get(f'/api/analysis/{run_id}')
        point = (record.get('phase'), record.get('fraction'))
        if not seen or seen[-1] != point:
            seen.append(point)
            print(f'    stage {point[0]} @ {point[1]}')
        if record['status'] in ('completed', 'failed', 'interrupted'):
            return record, seen
        time.sleep(2)
    raise TimeoutError(f'run {run_id} did not finish')


def main():
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / 'outputs/fix90_acceptance' / run_id
    out.mkdir(parents=True, exist_ok=True)
    checks, smoke = {}, {}
    before = hashes()
    (out / 'hashes_before.json').write_text(json.dumps(before, indent=2), encoding='utf-8')

    print('1. health')
    checks['health'] = get('/api/health')['api_availability'] is True

    print('2. dataset list has no dangling row')
    datasets = get('/api/datasets')
    unavailable = [d for d in datasets if d.get('nodeCount') in (None, 0) and d.get('validationStatus') is None]
    checks['no_dangling_dataset'] = not unavailable
    smoke['dataset_count'] = len(datasets)

    print('3. duplicate ZIP upload reuses the dataset and still starts a run')
    status, started = post('/api/analysis/upload', raw=ADSYNTH_ZIP.read_bytes(),
                           headers={'Content-Type': 'application/zip', 'X-Upload-Filename': ADSYNTH_ZIP.name})
    checks['upload_accepted_202'] = status == 202
    adsynth_run = started['runId']
    smoke['adsynth_run_id'] = adsynth_run
    smoke['dataset_reused'] = started.get('datasetReused')
    checks['run_in_history_while_running'] = any(
        row['runId'] == adsynth_run for row in get('/api/analysis/history')['runs'])

    print('4. follow the ADSynth run')
    record, seen = follow(adsynth_run)
    checks['adsynth_completed'] = record['status'] == 'completed'
    fractions = [f for _, f in seen if isinstance(f, (int, float))]
    checks['progress_monotonic'] = fractions == sorted(fractions)
    checks['progress_terminal_is_one'] = fractions[-1] == 1.0 if fractions else False
    smoke['adsynth_stages'] = [s for s, _ in seen]

    result = get(f'/api/analysis/{adsynth_run}/result')
    (out / 'adsynth_result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    selection = result.get('task_selection') or {}
    smoke['adsynth'] = {
        'analysis_level': result['analysis_level'], 'comparison_status': result['comparison_status'],
        'selected_task': {k: (selection.get('selected') or {}).get(k)
                          for k in ('entry_name', 'target_name', 'goal_mode', 'horizon', 'route_count',
                                    'adaptive_gate_pass', 'target_security_class')},
        'selector_uses_q': selection.get('uses_q_table_or_outcomes'),
        'methods': sorted(result.get('methods') or {}),
        'win_tie_loss': result.get('win_tie_loss'),
        'q_over_dp': ((result.get('methods') or {}).get('q_learning') or {}).get('qOverDp'),
        'training': {k: (result.get('training_summary') or {}).get(k)
                     for k in ('trained', 'seeds', 'completed_seeds', 'not_trained_reason')},
        'choke_points': len(result.get('choke_points') or []),
        'hard_choke_points': len([c for c in result.get('choke_points') or [] if c['label'].startswith('hard_')]),
    }
    checks['selector_blind_to_q'] = selection.get('uses_q_table_or_outcomes') is False
    checks['adsynth_adaptive'] = result['analysis_level'] == 'adaptive_comparison'
    if checks['adsynth_adaptive']:
        methods = result.get('methods') or {}
        checks['all_five_methods'] = {'q_learning', 'bfs', 'dijkstra', 'replanning_dijkstra',
                                      'exact_dp'} <= set(methods)
        checks['dp_is_oracle'] = (methods.get('exact_dp') or {}).get('role') == 'oracle'
        checks['replay_valid'] = all(m.get('replay_valid') for m in methods.values())
        checks['win_tie_loss_present'] = bool(result.get('win_tie_loss'))
        checks['trained_all_frozen_seeds'] = (
            (result['training_summary'].get('completed_seeds') == len(result['training_summary'].get('seeds') or []))
            and bool(result['training_summary'].get('seeds')))
    checks['choke_points_have_identity_key'] = all(
        c['identity'].get('key') for c in result.get('choke_points') or []) if result.get('choke_points') else None
    checks['route_steps_have_ids'] = all(
        s.get('source_id') and s.get('target_id') for r in result['routes'] for s in r['steps'])

    print('5. schema validation')
    import jsonschema
    schema = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
    jsonschema.validate(result, schema)
    checks['adsynth_schema_valid'] = True

    print('6. reopening does not recompute')
    directory = ROOT / 'outputs/analysis_runs' / adsynth_run
    mtime = (directory / 'result.json').stat().st_mtime_ns
    checks['reopen_identical'] = get(f'/api/analysis/{adsynth_run}/result') == result
    checks['reopen_did_not_rewrite'] = (directory / 'result.json').stat().st_mtime_ns == mtime

    print('7. A3 is analysed but never trained')
    status, a3_started = post('/api/analysis/auto', {'datasetId': A3_DATASET})
    checks['a3_accepted_202'] = status == 202
    a3_run = a3_started['runId']
    smoke['a3_run_id'] = a3_run
    a3_record, a3_seen = follow(a3_run)
    a3_fractions = [f for _, f in a3_seen if isinstance(f, (int, float))]
    checks['a3_progress_monotonic'] = a3_fractions == sorted(a3_fractions)
    checks['a3_no_zip_stage'] = not ({'receiving_zip', 'validating_zip', 'importing_dataset'}
                                     & {s for s, _ in a3_seen})
    if a3_record['status'] == 'completed':
        a3_result = get(f'/api/analysis/{a3_run}/result')
        (out / 'a3_result.json').write_text(json.dumps(a3_result, indent=2, ensure_ascii=False), encoding='utf-8')
        summary = a3_result.get('training_summary') or {}
        checks['a3_not_trained'] = summary.get('trained') is False
        checks['a3_reason_is_empirical'] = summary.get('not_trained_reason') == 'empirical_validation_dataset'
        checks['a3_no_methods'] = not (a3_result.get('methods') or {})
        checks['a3_no_win_tie_loss'] = 'win_tie_loss' not in a3_result
        jsonschema.validate(a3_result, schema)
        smoke['a3'] = {'analysis_level': a3_result['analysis_level'],
                       'comparison_status': a3_result['comparison_status'],
                       'choke_points': len(a3_result.get('choke_points') or []),
                       'training_summary': summary}
    else:
        smoke['a3'] = {'status': a3_record['status'], 'error': a3_record.get('error')}
        checks['a3_not_trained'] = None

    print('8. soft delete from history keeps the artifacts')
    status, hidden = delete(f'/api/analysis/{a3_run}/history')
    checks['history_soft_delete'] = status == 200 and (directory.parent / a3_run / 'result.json').is_file() \
        if (directory.parent / a3_run).is_dir() else status == 200
    checks['hidden_run_not_in_history'] = not any(
        row['runId'] == a3_run for row in get('/api/analysis/history')['runs'])

    print('9. Review 2 integrity after everything')
    checks['review2_current_ok'] = bool(get('/api/review2/current').get('run_id'))
    after = hashes()
    (out / 'hashes_after.json').write_text(json.dumps(after, indent=2), encoding='utf-8')
    checks['frozen_hashes_unchanged'] = after == before

    smoke['checks'] = checks
    smoke['run_id'] = run_id
    (out / 'smoke.json').write_text(json.dumps(smoke, indent=2, ensure_ascii=False), encoding='utf-8')
    (out / 'run_ids.json').write_text(json.dumps(
        {'adsynth': adsynth_run, 'a3': a3_run, 'preflight': None}, indent=2), encoding='utf-8')

    failed = [name for name, value in checks.items() if value is False]
    print('\n=== SMOKE SUMMARY ===')
    for name, value in checks.items():
        print(f'  {"OK " if value is True else "-- " if value is None else "FAIL"} {name}: {value}')
    print('ACCEPTANCE_DIR=' + str(out))
    print('FAILED_CHECKS=' + json.dumps(failed))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
