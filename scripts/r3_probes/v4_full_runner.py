"""V4 full-plan orchestrator: 41 tasks x 3 manifest seeds x 5 Q seeds = 615 runs.

Fail-closed on SOURCE_LOCK_V4 mismatch. Atomic rows + per-row sha256 marker; resume skips valid rows;
partial/invalid rows quarantined; one run per (task,manifest,qseed); run_observed timeout + RAM guard; worker pool.
Drives the locked research_entry worker; no plan/model/semantics change here.

usage: python scripts/r3_probes/v4_full_runner.py <status|full|resume> [--workers N]
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
O = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1'
FULL_PLAN = O / 'FULL_PLAN_V4.json'
SOURCE_LOCK = O / 'SOURCE_LOCK_V4.json'
RUNS = O / 'full_runs_v4'
ROWS = RUNS / 'rows'
QUAR = RUNS / 'quarantine'
PROGRESS = RUNS / 'progress.json'
ENTRY = ROOT / 'src/rladpath/env/goal_a_v4/research_entry.py'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_locked():
    plan = json.loads(FULL_PLAN.read_text(encoding='utf-8'))
    lock = json.loads(SOURCE_LOCK.read_text(encoding='utf-8'))
    bad = [p for p, h in lock['files'].items() if not (ROOT / p).is_file() or sha(ROOT / p) != h]
    if bad:
        raise SystemExit('SOURCE_LOCK mismatch (fail closed): ' + ', '.join(bad))
    if sha(FULL_PLAN) != (O / 'FULL_PLAN_V4.sha256').read_text().strip():
        raise SystemExit('FULL_PLAN self-SHA mismatch')
    tp = json.loads((ROOT / plan['task_plan']).read_text(encoding='utf-8'))
    if sha(ROOT / plan['task_plan']) != plan['task_plan_sha256']:
        raise SystemExit('task plan SHA mismatch')
    return plan, lock, tp


def all_runs(plan):
    out = []
    for idx in range(plan['task_count']):
        for ms in plan['manifest_seeds']:
            for qs in plan['q_seeds']:
                out.append((idx, ms, qs))
    return out


def row_path(idx, ms, qs):
    return ROWS / f'task_{idx}_m{ms}_q{qs}.json'


def valid_row(idx, ms, qs, plan, tp):
    rp, mk = row_path(idx, ms, qs), row_path(idx, ms, qs).with_suffix('.sha256.json')
    if not rp.is_file() or not mk.is_file():
        return False
    try:
        r = json.loads(rp.read_text(encoding='utf-8'))
        m = json.loads(mk.read_text(encoding='utf-8'))
        return (m['sha256'] == sha(rp) and r.get('status') == 'complete' and r.get('task_index') == idx
                and r.get('manifest_seed') == ms and r.get('q_seed') == qs and r.get('episodes') == 50000
                and r.get('horizon') == 8 and r.get('full_witness_replay') is True
                and r.get('dataset_sha256') == plan['dataset_sha256']
                and r['metrics']['q']['return'] <= r['metrics']['dp']['return'] + 1e-9)
    except (OSError, ValueError, KeyError):
        return False


def quarantine(idx, ms, qs):
    QUAR.mkdir(parents=True, exist_ok=True)
    for p in (row_path(idx, ms, qs), row_path(idx, ms, qs).with_suffix('.sha256.json')):
        if p.exists():
            p.rename(QUAR / f'{time.time_ns()}_{p.name}')


def run_one(job, plan):
    idx, ms, qs = job
    rp = row_path(idx, ms, qs)
    from rl_goal_a_v3_worker import run_observed
    attempt = RUNS / 'worker_logs' / f'{idx}_m{ms}_q{qs}_{time.time_ns()}'
    cmd = [sys.executable, str(ENTRY), '--dataset', str((ROOT / plan['dataset']).resolve()),
           '--plan', str((ROOT / plan['task_plan']).resolve()), '--plan-sha256', plan['task_plan_sha256'],
           '--model-sha256', plan['model_source_digest'], '--task-index', str(idx), '--manifest-seed', str(ms),
           '--q-seed', str(qs), '--episodes', '50000', '--output', str(rp.resolve())]
    obs = run_observed(cmd, attempt, timeout_seconds=plan['resources']['timeout_seconds'],
                       memory_limit_bytes=plan['resources']['ram_guard_bytes'], heartbeat_interval=5,
                       extra_env={'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'})
    ok = (obs['termination_source'] == 'completed' and obs['exit_code'] == 0 and rp.is_file()
          and obs['peak_rss_bytes'] <= plan['resources']['per_run_peak_gate_bytes'])
    if ok:
        mk = rp.with_suffix('.sha256.json')
        tmp = mk.with_suffix('.tmp')
        tmp.write_text(json.dumps({'sha256': sha(rp), 'peak_rss_bytes': obs['peak_rss_bytes'],
                                   'elapsed_seconds': obs['elapsed_seconds']}, sort_keys=True), encoding='utf-8')
        os.replace(tmp, mk)
    return job, ok, obs


def write_progress(plan, tp, done, total, failed, started):
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    payload = {'completed': done, 'total': total, 'failed': failed,
               'elapsed_seconds': time.monotonic() - started,
               'updated': datetime.now(timezone.utc).isoformat()}
    tmp = PROGRESS.with_suffix('.tmp')
    tmp.write_text(json.dumps(payload, indent=1), encoding='utf-8')
    os.replace(tmp, PROGRESS)


def status(plan, tp):
    runs = all_runs(plan)
    good = sum(valid_row(*j, plan, tp) for j in runs)
    corrupt = sum((row_path(*j).exists() or row_path(*j).with_suffix('.sha256.json').exists()) and not valid_row(*j, plan, tp) for j in runs)
    return {'total': len(runs), 'completed': good, 'corrupt_or_incomplete': corrupt, 'remaining': len(runs) - good}


def orchestrate(plan, tp, workers):
    ROWS.mkdir(parents=True, exist_ok=True)
    runs = all_runs(plan)
    pending = []
    for j in runs:
        if valid_row(*j, plan, tp):
            continue
        quarantine(*j)
        pending.append(j)
    total, started, failed = len(runs), time.monotonic(), []
    done = total - len(pending)
    print(f'resuming: {done}/{total} already valid; {len(pending)} to run on {workers} workers', flush=True)
    lock = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_one, j, plan): j for j in pending}
        for fut in concurrent.futures.as_completed(futs):
            job, ok, obs = fut.result()
            with lock:
                if ok and valid_row(*job, plan, tp):
                    done += 1
                else:
                    failed.append({'job': job, 'termination': obs['termination_source'], 'exit': obs['exit_code'],
                                   'peak': obs['peak_rss_bytes'], 'stderr': obs.get('stderr')})
                if (done % 20 == 0) or len(failed):
                    write_progress(plan, tp, done, total, failed, started)
                    print(f'{done}/{total} done, {len(failed)} failed', flush=True)
    write_progress(plan, tp, done, total, failed, started)
    final = status(plan, tp)
    final['failed'] = failed
    final['all_complete'] = final['completed'] == total and not failed
    (RUNS / 'RUN_SUMMARY.json').write_text(json.dumps(final, indent=1) + '\n', encoding='utf-8')
    print('FINAL', json.dumps({k: final[k] for k in ('total', 'completed', 'corrupt_or_incomplete', 'all_complete')}), flush=True)
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=['status', 'full', 'resume'])
    ap.add_argument('--workers', type=int, default=8)
    a = ap.parse_args()
    plan, lock, tp = load_locked()
    if a.command == 'status':
        print(json.dumps(status(plan, tp), indent=1))
    else:
        orchestrate(plan, tp, max(1, a.workers))


if __name__ == '__main__':
    main()
