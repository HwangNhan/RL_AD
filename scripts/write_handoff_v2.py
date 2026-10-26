"""Assemble the upload_performance_fix_v2 handoff JSON files from the recorded evidence (read-only inputs)."""
import json
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / sys.argv[1]
BASELINE = '7d03fabca31d4663a66131bc4178bee1'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def dump(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding='utf-8')


live = load(OUT / 'timings_live_runs.json')
base_result = load(ROOT / f'outputs/analysis_runs/{BASELINE}/result.json')
base_sel = load(ROOT / f'outputs/analysis_runs/{BASELINE}/task_selection.json')
shutil.copy2(ROOT / 'configs/amendments/A1_reliability_v1/amendment.yaml', OUT / 'amendment.yaml')

runs = []
for run in live['runs']:
    sel = load(ROOT / f"outputs/analysis_runs/{run['run_id']}/task_selection.json")
    gates = {p['target'][-4:]: p.get('adaptive_gate_reasons') for p in sel['considered_pairs'] if p['adaptive_gate_pass'] is not None}
    runs.append({'run_id': run['run_id'], 'total_seconds': run['timings']['total_seconds'],
                 'selection_seconds': run['timings']['spans']['task_selection'],
                 'analyze_seconds': run['timings']['spans']['analyze'],
                 'selector_calls': run['timings']['selector']['calls'],
                 'analyze_exact_recomputations': run['timings']['analyze']['calls'],
                 'gate_reasons_by_target_suffix': gates, 'cpu_load_at_start': run['cpu_load_percent_at_start']})
dump('timing_comparison.json', {
    'baseline': {'run_id': BASELINE, 'total_seconds': base_result['workflow']['elapsed_seconds'],
                 'selection_seconds': base_sel['elapsed_seconds']},
    'after_runs': runs,
    'verdict': ('NOT a valid speed-up. The 3 runs (187.5-194.7 s) were faster only because the Tier-0 gates '
                '(DOMAIN ADMINS, ADMINISTRATORS) stopped at a shared 8 s deadline with enumeration_inconclusive_timeout '
                'instead of completing as in the baseline (adaptive_value_gap_0.000). That regression was fixed after the '
                'runs (gate now gets the selector remaining deadline; offline check: DOMAIN ADMINS gate complete again, 89 s). '
                'No further auto runs were made (limit 3). Expected end-to-end time with the fix: back near the ~266 s baseline.'),
    'b3_reuse_on_real_graph': ('refused by the identity check: the V2.2 gate env uses a filtered catalog (63 actions) '
                               'while the selector enumerates on the full catalog (22848); equal graphs, different '
                               'catalog fingerprints, so the enumeration is not provably the same evidence'),
})

same = all(r.get('q_over_dp') == base_result['methods']['q_learning']['qOverDp']
           and r.get('win_tie_loss') == base_result.get('win_tie_loss')
           and (r.get('selected_task') or {}).get('target_name') == base_result['dataset']['target_name']
           and len(r.get('choke_labels') or []) == len(base_result['choke_points']) for r in live['runs'])
dump('correctness_comparison.json', {
    'baseline_run': BASELINE,
    'per_run': [{'run_id': r['run_id'], 'analysis_level': r.get('analysis_level'),
                 'selected': (r.get('selected_task') or {}).get('target_name'), 'q_over_dp': r.get('q_over_dp'),
                 'win_tie_loss': r.get('win_tie_loss'), 'replay_valid': r.get('replay_valid'),
                 'choke_points': len(r.get('choke_labels') or [])} for r in live['runs']],
    'final_results_identical_to_baseline': same,
    'selector_internal_difference': 'Tier-0 gate verdicts were inconclusive in these runs (regression, fixed afterwards); the selected task and its full result were unchanged',
})

intake = load(OUT / 'upload_acceptance_intake.json')
http = load(OUT / 'upload_acceptance_http.json')
dump('upload_acceptance.json', {
    'fresh_production_imports': {'passed': intake['passed'], 'failed': intake['failed'],
                                 'demo_registry_touched': intake['demo_registry_touched']},
    'http_isolated': {'steps': [{k: v for k, v in s.items() if k != 'body'} for s in http['steps']], 'pass': http['pass']},
    'http_filesystem_failure': 'covered by tests (cannot be induced safely on a real disk): 503 filesystem_error',
    'real_upload_demo_root': {'status': 201, 'dataset_id': 'UP_9e8cbde175c144b9', 'seconds': 1.49, 'attempts': 1},
})

manifest = yaml.safe_load((ROOT / 'configs/amendments/A1_reliability_v1/amendment.yaml').read_text(encoding='utf-8'))
dump('changed_files.json', {
    'amendment': {'id': manifest['id'], 'manifest_sha256': manifest['manifest_sha256'],
                  'files': [{k: f[k] for k in ('path', 'old_sha256', 'new_sha256', 'locked_in', 'change')} for f in manifest['files']],
                  'also_changed_unlocked': manifest['also_changed_unlocked']},
    'new': ['src/rladpath/amendments.py', 'scripts/build_amendment.py', 'scripts/write_handoff_v2.py',
            'tests/test_amendment_a1.py', 'tests/test_commit_rename.py', 'tests/test_ground_truth_status.py'],
    'unlocked_changed': ['src/rladpath/api/service.py (cleanup never masks; all filesystem errors 503)',
                         'src/rladpath/experiment_v2/unified_v22.py (whole-result inconclusive on unfinished counterfactual/gate; shared deadline)',
                         'src/rladpath/experiment_v2/auto_task_selection.py (enumeration identity + gate gets selector remaining deadline)',
                         'src/rladpath/experiment_v2/auto_analysis.py (gate accepts enumeration + absolute deadline)',
                         'src/rladpath/experiment_v2/task_evidence.py (deadline_reached = incomplete)',
                         'scripts/fix90_finish_integrity.py, scripts/upload_http_acceptance.py',
                         'tests/test_label_task_deadline.py, tests/test_task_evidence_reuse.py, tests/test_upload_filesystem_retry.py'],
    'locked_configs_changed': [], 'official_artifacts_changed': [],
})
dump('test_summary.json', {
    'focused_backend': {'passed': 553, 'skipped': 16, 'deselected': 1, 'failed': 0, 'log': 'pytest_focused.log'},
    'after_regression_fix': {'passed': 136, 'files': 'amendment, selector x3, task evidence, fingerprint guard'},
    'frontend': 'not changed in this round',
    'full_backend': 'not run in this round',
})
dump('remaining_issues.json', {
    'performance': ['B3 reuse cannot apply on the real graph: gate catalog (63 filtered actions) differs from the '
                    'selector catalog (22848); a provably equivalent design needs approval (e.g. selector enumerating '
                    'on the gate env catalog, which changes what the selector measures)',
                    'With the gate regression fixed, end-to-end time is expected near the ~266 s baseline (<5 min, not <3 min); not re-measured (3-run limit)'],
    'hygiene': ['tests/test_upload_workflow.py writes to the real outputs/upload_diagnostics/intake_attempts.jsonl (log lines from test uploads); not an artifact'],
    'state': ['configs/datasets/UP_9e8cbde175c144b9.yaml is the new demo registration from the requested real upload',
              'API :8000 now runs from this session (background task); after the regression fix it must be restarted again to pick up the selector change'],
})
print('handoff written', OUT)
