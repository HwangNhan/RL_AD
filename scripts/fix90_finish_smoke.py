"""Read-only live HTTP smoke for the fix90 finish audit. Starts no analysis, trains nothing, writes only OUT_DIR.

    python scripts/fix90_finish_smoke.py BASE_URL OUT_DIR ADAPTIVE_RUN_ID A3_RUN_ID
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_Q_OVER_DP = 0.989531
BASELINES = ('bfs', 'dijkstra', 'replanning_dijkstra')
METHODS = {'q_learning', 'bfs', 'dijkstra', 'replanning_dijkstra', 'exact_dp'}


def fetch(base, path, method='GET'):
    request = urllib.request.Request(base + path, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def main(base, out_dir, adaptive_run, a3_run):
    out = Path(out_dir)
    checks, notes = {}, {}

    status, body = fetch(base, '/api/health')
    checks['health'] = status == 200 and json.loads(body).get('api_availability') is True

    status, body = fetch(base, '/api/datasets')
    datasets = json.loads(body) if status == 200 else []
    checks['dataset_list'] = status == 200 and isinstance(datasets, list) and len(datasets) > 0
    notes['dataset_count'] = len(datasets)
    summaries = {}
    for row in datasets:
        s, b = fetch(base, f"/api/datasets/{row['id']}")
        summaries[row['id']] = s
    checks['dataset_summaries_200'] = bool(summaries) and all(s == 200 for s in summaries.values())
    notes['dataset_summary_status'] = summaries

    status, body = fetch(base, '/api/analysis/history')
    history = json.loads(body).get('runs', []) if status == 200 else []
    checks['unified_history'] = status == 200
    notes['history_rows'] = len(history)
    notes['history_status_counts'] = {s: sum(r.get('status') == s for r in history)
                                      for s in sorted({r.get('status') for r in history})}
    checks['history_has_no_running_rows'] = not any(r.get('status') == 'running' for r in history)

    result_file = ROOT / 'outputs/analysis_runs' / adaptive_run / 'result.json'
    mtime_before = result_file.stat().st_mtime_ns
    file_sha_before = hashlib.sha256(result_file.read_bytes()).hexdigest()
    s1, first = fetch(base, f'/api/analysis/{adaptive_run}/result')
    s2, second = fetch(base, f'/api/analysis/{adaptive_run}/result')
    checks['adaptive_result_200'] = s1 == s2 == 200
    checks['result_twice_byte_identical'] = first == second
    checks['result_mtime_unchanged'] = result_file.stat().st_mtime_ns == mtime_before
    checks['result_file_unchanged'] = hashlib.sha256(result_file.read_bytes()).hexdigest() == file_sha_before
    result = json.loads(first)
    methods = result.get('methods') or {}
    q_over_dp = (methods.get('q_learning') or {}).get('qOverDp')
    wtl = result.get('win_tie_loss') or {}
    checks['adaptive_level'] = result.get('analysis_level') == 'adaptive_comparison'
    checks['comparison_eligible'] = result.get('comparison_status') == 'eligible'
    checks['trained_true'] = (result.get('training_summary') or {}).get('trained') is True
    checks['five_methods'] = set(methods) == METHODS
    checks['dp_is_oracle'] = (methods.get('exact_dp') or {}).get('role') == 'oracle'
    checks['q_over_dp_0_989531'] = isinstance(q_over_dp, (int, float)) and round(q_over_dp, 6) == EXPECTED_Q_OVER_DP
    checks['wtl_5_0_0_vs_three_baselines'] = all(
        (wtl.get(b) or {}).get('win') == 5 and (wtl.get(b) or {}).get('tie') == 0 and (wtl.get(b) or {}).get('loss') == 0
        for b in BASELINES)
    s, status_body = fetch(base, f'/api/analysis/{adaptive_run}')
    checks['adaptive_status_completed'] = s == 200 and json.loads(status_body).get('status') == 'completed'
    notes['adaptive'] = {'q_over_dp': q_over_dp, 'win_tie_loss': wtl,
                         'selected': (result.get('task_selection') or {}).get('selected')}

    s, body = fetch(base, f'/api/analysis/{a3_run}/result')
    a3 = json.loads(body) if s == 200 else {}
    checks['a3_result_200'] = s == 200
    checks['a3_not_trained'] = (a3.get('training_summary') or {}).get('trained') is False
    checks['a3_methods_empty'] = a3.get('methods') == {}
    checks['a3_no_win_tie_loss'] = 'win_tie_loss' not in a3
    notes['a3'] = {'analysis_level': a3.get('analysis_level'),
                   'not_trained_reason': (a3.get('training_summary') or {}).get('not_trained_reason')}

    s1, dev1 = fetch(base, '/api/rl-development/current')
    s2, dev2 = fetch(base, '/api/rl-development/current')
    development = json.loads(dev1) if s1 == 200 else {}
    checks['rl_development_200'] = s1 == s2 == 200
    checks['rl_development_read_only_flag'] = development.get('read_only') is True
    checks['rl_development_idempotent'] = dev1 == dev2
    checks['rl_development_all_stages'] = development.get('available_stages') == development.get('stage_count') == 9
    s, _ = fetch(base, '/api/rl-development/current', method='POST')
    checks['rl_development_rejects_post'] = s == 405

    s, body = fetch(base, '/api/review2/current')
    checks['review2_current_verifies'] = s == 200 and bool(json.loads(body).get('run_id'))

    report = {'base': base, 'checks': checks, 'notes': notes,
              'failed': [k for k, v in checks.items() if v is not True]}
    (out / 'live_smoke.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    for name, value in checks.items():
        print(f"  {'OK ' if value is True else 'FAIL'} {name}")
    print('FAILED=' + json.dumps(report['failed']))
    return 1 if report['failed'] else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:5]))
