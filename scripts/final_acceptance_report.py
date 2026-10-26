"""Build live_runs_final.json / timing_comparison.json / correctness_comparison.json for the final acceptance set."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / sys.argv[1]
BASELINE = '7d03fabca31d4663a66131bc4178bee1'
INVALIDATED = ['bf54529fd70245799b88a5ac2f067a0b', '16020096191e4bd98912a6e853813378', '2149cd7419f1404796ab1411a64d5225']


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def gates(run):
    sel = load(ROOT / f'outputs/analysis_runs/{run}/task_selection.json')
    return {p['target'][-6:]: p.get('adaptive_gate_reasons') or ('PASS' if p['adaptive_gate_pass'] else None)
            for p in sel['considered_pairs'] if p['adaptive_gate_pass'] is not None}, sel


raw = load(OUT / 'live_runs_raw.json')
src_hash = hashlib.sha256((OUT / 'source_hashes.txt').read_bytes()).hexdigest()
amend_hash = hashlib.sha256((ROOT / 'configs/amendments/A1_reliability_v1/amendment.yaml').read_bytes()).hexdigest()
base = load(ROOT / f'outputs/analysis_runs/{BASELINE}/result.json')
base_gates, base_sel = gates(BASELINE)
base_chokes = sorted((c['identity'].get('key'), c['label']) for c in base['choke_points'])

runs, checks = [], []
for r in raw['runs']:
    rid = r['run_id']
    res = load(ROOT / f'outputs/analysis_runs/{rid}/result.json') if r['status'] == 'completed' else {}
    g, sel = gates(rid)
    chokes = sorted((c['identity'].get('key'), c['label']) for c in res.get('choke_points', []))
    t = r.get('timings') or {}
    row = {'run_id': rid, 'source_hash_manifest_sha256': src_hash, 'amendment_file_sha256': amend_hash,
           'dataset_id': 'UP_9e8cbde175c144b9', 'graph_sha256': r.get('graph_sha256'),
           'selected_task': r.get('selected_task'), 'selector_outcome': sel.get('outcome'),
           'selector_stop_reason': sel.get('stop_reason'), 'analysis_level': res.get('analysis_level'),
           'ground_truth_status': res.get('ground_truth_status'), 'total_seconds': t.get('total_seconds'),
           'stage_seconds': t.get('spans'), 'selector_calls': (t.get('selector') or {}).get('calls'),
           'analyze_calls': (t.get('analyze') or {}).get('calls'), 'q_over_dp': r.get('q_over_dp'),
           'win_tie_loss': r.get('win_tie_loss'), 'replay_valid': r.get('replay_valid'),
           'routes': [x['method'] for x in res.get('routes', [])], 'choke_labels': chokes,
           'gate_verdicts_by_target': g, 'worker_terminal_state': r['status'],
           'protected_hashes_unchanged': r['protected_hashes_unchanged']}
    runs.append(row)
    checks.append({
        'run_id': rid,
        'completed_under_5_min': r['status'] == 'completed' and (t.get('total_seconds') or 1e9) < 300,
        'not_inconclusive': res.get('analysis_level') not in (None, 'inconclusive'),
        'same_task_as_baseline': (row['selected_task'] or {}).get('target_name') == base['dataset']['target_name'],
        'q_over_dp_equal': row['q_over_dp'] == base['methods']['q_learning']['qOverDp'],
        'wtl_equal': row['win_tie_loss'] == base.get('win_tie_loss'),
        'replay_all_valid': all((row['replay_valid'] or {}).values()),
        'gate_verdicts_equal': g == base_gates,
        'choke_labels_equal': chokes == base_chokes,
        'protected_unchanged': row['protected_hashes_unchanged']})

(OUT / 'live_runs_final.json').write_text(json.dumps(
    {'acceptance_set': 'final', 'invalidated_by_post_run_fix': INVALIDATED, 'runs': runs}, indent=2,
    ensure_ascii=False, default=str), encoding='utf-8')
totals = [r['total_seconds'] for r in runs]
(OUT / 'timing_comparison.json').write_text(json.dumps({
    'baseline': {'run_id': BASELINE, 'total_seconds': base['workflow']['elapsed_seconds'], 'selection_seconds': base_sel['elapsed_seconds']},
    'final_runs_total_seconds': totals,
    'invalidated_runs': {'ids': INVALIDATED, 'reason': 'gate cut off at 8 s; fixed after those runs'},
    'speedup_claimed': False,
    'note': 'No speed-up is claimed: B3 deferred (reuse refused on the real graph, catalogs differ).'}, indent=2), encoding='utf-8')
(OUT / 'correctness_comparison.json').write_text(json.dumps({'baseline': BASELINE, 'checks': checks,
    'all_pass': all(all(v for k, v in c.items() if k != 'run_id') for c in checks)}, indent=2), encoding='utf-8')
for r, c in zip(runs, checks):
    print(r['run_id'], r['analysis_level'], r['ground_truth_status'], r['total_seconds'], (r['selected_task'] or {}).get('target_name'),
          {k: v for k, v in c.items() if k != 'run_id' and v is not True} or 'ALL CHECKS PASS')
print('totals', totals, 'baseline', base['workflow']['elapsed_seconds'])
