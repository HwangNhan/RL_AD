"""Phase 1 single-case driver: run one 50,000-episode research job per profile (incl FULL), observed.

Uses the locked research_entry worker through run_observed (RAM + timeout guards). No plan change, no tuning.
usage: python -I scripts/r3_probes/v4_single_case.py <dataset> <plan> <plan_sha> <model_sha> <out_dir>
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from rl_goal_a_v3_worker import run_observed

PY = sys.executable
ENTRY = ROOT / 'src/rladpath/env/goal_a_v4/research_entry.py'
INDICES = [0, 10, 20, 30, 40]   # first task of ACL, KERBEROS, GPO, MIXED, FULL (sorted-SID rule, not outcome)
SEED = 20261104
Q_SEED = 1
EPISODES = 50000


def run_one(dataset, plan, plan_sha, model_sha, out_dir, index, tag):
    row = out_dir / f'single_{tag}_{index}_{SEED}.json'
    attempt = out_dir / f'attempt_{tag}_{index}_{int(time.time_ns())}'
    cmd = [PY, str(ENTRY), '--dataset', str(Path(dataset).resolve()), '--plan', str(Path(plan).resolve()),
           '--plan-sha256', plan_sha, '--model-sha256', model_sha, '--task-index', str(index),
           '--manifest-seed', str(SEED), '--q-seed', str(Q_SEED), '--episodes', str(EPISODES),
           '--output', str(row.resolve())]
    obs = run_observed(cmd, attempt, timeout_seconds=1800, memory_limit_bytes=3 * 1024 ** 3,
                       heartbeat_interval=2, extra_env={'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'})
    return row, obs


def main(dataset, plan, plan_sha, model_sha, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_tasks = json.loads(Path(plan).read_text(encoding='utf-8'))['tasks']
    rows = []
    for index in INDICES:
        row, obs = run_one(dataset, plan, plan_sha, model_sha, out_dir, index, 'case')
        ok = obs['termination_source'] == 'completed' and row.is_file() and obs['peak_rss_bytes'] <= 2.7 * 1024 ** 3
        r = json.loads(row.read_text(encoding='utf-8')) if row.is_file() else {}
        m = r.get('metrics') or {}
        q, dp, dij, gr = m.get('q', {}), m.get('dp', {}), m.get('dijkstra', {}), m.get('greedy', {})
        rows.append({'task_index': index, 'profile': plan_tasks[index]['profile'], 'entry': plan_tasks[index]['entry'],
                     'target': plan_tasks[index]['target'], 'horizon': r.get('horizon'), 'd_star': r.get('d_star'),
                     'witness_types': plan_tasks[index].get('witness_types'),
                     'witness_len': len(r.get('witness') or []),
                     'full_witness_replay': r.get('full_witness_replay'),
                     'action_count': len(r.get('actions') or {}),
                     'q_sha256': r.get('q_sha256'),
                     'return': q.get('return'), 'p_goal': q.get('p_goal'), 'p_detected': q.get('p_detected'),
                     'expected_real_actions': q.get('expected_real_actions'),
                     'dijkstra': dij.get('return'), 'greedy': gr.get('return'), 'dp': dp.get('return'),
                     'termination_counts': r.get('termination_counts'),
                     'elapsed_seconds': obs['elapsed_seconds'], 'peak_rss_bytes': obs['peak_rss_bytes'],
                     'termination_source': obs['termination_source'], 'exit_code': obs['exit_code'],
                     'completed_ok': ok, 'result_file': str(row)})
        print(json.dumps({k: rows[-1][k] for k in ('task_index', 'profile', 'completed_ok', 'q_sha256', 'return', 'dp', 'elapsed_seconds', 'peak_rss_bytes')}), flush=True)
    # reproducibility: repeat index 0
    rep_row, rep_obs = run_one(dataset, plan, plan_sha, model_sha, out_dir, INDICES[0], 'repeat')
    rep = json.loads(rep_row.read_text(encoding='utf-8')) if rep_row.is_file() else {}
    repro = {'task_index': INDICES[0], 'first_q_sha256': rows[0]['q_sha256'], 'repeat_q_sha256': rep.get('q_sha256'),
             'reproducible': rows[0]['q_sha256'] is not None and rows[0]['q_sha256'] == rep.get('q_sha256')}
    print(json.dumps(repro), flush=True)
    summary = {'dataset': dataset, 'cases': rows, 'reproducibility': repro,
               'all_completed': all(r['completed_ok'] for r in rows),
               'no_q_over_dp': all((r['return'] is None or r['dp'] is None or r['return'] <= r['dp'] + 1e-9) for r in rows),
               'peak_under_3gib': all(r['peak_rss_bytes'] <= 3 * 1024 ** 3 for r in rows)}
    (out_dir / 'SINGLE_CASE_SUMMARY.json').write_text(json.dumps(summary, indent=1) + '\n', encoding='utf-8')
    print('SUMMARY', json.dumps({k: summary[k] for k in ('all_completed', 'no_q_over_dp', 'peak_under_3gib')}))


if __name__ == '__main__':
    main(*sys.argv[1:6])
