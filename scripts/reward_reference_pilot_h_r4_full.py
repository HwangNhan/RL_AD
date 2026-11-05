"""Sequential driver for the full pilot H = d* + 1 with the plan-r4 runner (approved 2026-11-02: "Tôi duyệt chạy pilot H = d* + 1
trên 15 task × 5 seed với cấu hình hiện tại bằng simulator nhanh r4").

    python scripts/reward_reference_pilot_h_r4_full.py <pilot_plan.yaml> <out dir>

Runs scripts/reward_reference_pilot_h_r4.py (unchanged, hash-locked) one tuning entry at a time, in the plan's order, so that
after every entry the invariants are checked before anything else runs. Nothing is computed here:
* before starting (and so before any resume): refuse if a worker / parent of the runner is still alive (orphan check);
* after each entry: stop (exit 3) on a mismatch or an order violation beyond the tolerance:
  DP_filtered > DP_full, Q (any checkpoint) > DP_filtered, a DP policy whose evaluated value differs from its DP value,
  exceeds_dp_* flags, recorder / trainer success-rate disagreement;
* stop (exit 4) if the runner itself exits non-zero.
Completed, failed and inconclusive rows are the runner's; the runner never re-runs a (entry, stage) or (entry, seed) row.
Every step is appended to <out dir>/driver.jsonl.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import psutil
import yaml

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / 'scripts' / 'reward_reference_pilot_h_r4.py'


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def log(out, row):
    row = {'time': time.strftime('%Y-%m-%dT%H:%M:%S'), **row}
    with open(Path(out) / 'driver.jsonl', 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
    print(json.dumps(row), flush=True)


def orphans():
    found = []
    for proc in psutil.process_iter(['pid', 'cmdline']):
        cmd = ' '.join(proc.info.get('cmdline') or [])
        if 'reward_reference_pilot_h_r4.py' in cmd and proc.pid != psutil.Process().pid:
            found.append({'pid': proc.pid, 'cmdline': cmd})
    return found


def violations(out, entry, tol):
    rows = [r for r in read_lines(Path(out) / 'results.jsonl') if r['entry'] == entry]
    base = {r['stage']: r for r in rows if r.get('seed') is None}
    full = base.get('dp_full', {}).get('dp_value')
    filtered = base.get('dp_filtered', {}).get('dp_value')
    found = []
    if full is not None and filtered is not None and filtered > full + tol:
        found.append({'kind': 'dp_filtered_above_dp_full', 'dp_full': full, 'dp_filtered': filtered})
    for stage in ('dp_full', 'dp_filtered'):
        if base.get(stage, {}).get('status') == 'complete' and not base[stage].get('policy_value_equals_dp'):
            found.append({'kind': 'dp_policy_value_mismatch', 'stage': stage})
    for r in rows:
        if r.get('stage') != 'q_learning' or r.get('status') != 'complete':
            continue
        if r.get('trainer_success_rate_matches_recorder') is False:
            found.append({'kind': 'recorder_mismatch', 'seed': r['seed']})
        for point in r.get('curve', []):
            v = point.get('return')
            if point.get('exceeds_dp_full') or point.get('exceeds_dp_filtered') or \
                    (v is not None and filtered is not None and v > filtered + tol):
                found.append({'kind': 'q_above_dp', 'seed': r['seed'], 'episode': point['episode'], 'return': v,
                              'dp_filtered': filtered, 'dp_full': full})
    return found


def main():
    plan_path, out = sys.argv[1:3]
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    alive = orphans()
    if alive:
        log(out, {'event': 'refused', 'reason': 'runner processes still alive (possible orphans)', 'processes': alive})
        raise SystemExit(2)
    log(out, {'event': 'start', 'plan': str(plan_path), 'done_rows': len(read_lines(out / 'results.jsonl'))})
    for entry in r3['split']['tuning_entries']:
        t0 = time.perf_counter()
        with open(out / 'runner_stdout.log', 'a', encoding='utf-8') as handle:
            code = subprocess.call([sys.executable, str(RUNNER), str(plan_path), str(out), '--entry', entry.rsplit('-', 1)[1]],
                                   stdout=handle, stderr=subprocess.STDOUT)
        rows = [r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry]
        status = {}
        for r in rows:
            status[r['status']] = status.get(r['status'], 0) + 1
        found = violations(out, entry, plan['tolerance'])
        log(out, {'event': 'entry_done', 'entry': entry, 'runner_exit_code': code, 'seconds': round(time.perf_counter() - t0, 1),
                  'rows': len(rows), 'status_counts': status, 'violations': found})
        if code != 0:
            log(out, {'event': 'stopped', 'reason': f'runner exit code {code}', 'entry': entry})
            raise SystemExit(4)
        if found:
            log(out, {'event': 'stopped', 'reason': 'invariant violation: investigate before resuming', 'entry': entry})
            raise SystemExit(3)
    log(out, {'event': 'finished'})


if __name__ == '__main__':
    main()
