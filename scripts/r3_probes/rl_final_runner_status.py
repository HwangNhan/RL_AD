"""Read-only status of the rl_final_completion runner: processes, ancestry, job objects, saved progress. It stops and starts nothing.

    python scripts/r3_probes/rl_final_runner_status.py
"""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import time

import psutil

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
ROWS = OUT / 'run_rows'


def in_job(pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    result = wintypes.BOOL()
    ok = kernel.IsProcessInJob(handle, None, ctypes.byref(result))
    kernel.CloseHandle(handle)
    return bool(result.value) if ok else None


def describe(proc):
    with proc.oneshot():
        return {'pid': proc.pid, 'name': proc.name(), 'started': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(proc.create_time())), 'in_job_object': in_job(proc.pid), 'command': ' '.join(proc.cmdline())[:170]}


def main():
    runners, jobs = [], []
    for proc in psutil.process_iter():
        try:
            line = ' '.join(proc.cmdline())
        except psutil.Error:
            continue
        if 'rl_final_completion_runner.py' in line:
            (jobs if ' job full ' in line else runners).append(proc)
    report = {'checked_at': time.strftime('%Y-%m-%d %H:%M:%S%z'), 'orchestrators': [], 'workers': [describe(p) for p in jobs]}
    for proc in runners:
        row = describe(proc)
        chain = []
        try:
            for parent in proc.parents():
                chain.append(describe(parent))
        except psutil.Error:
            pass
        row['ancestors'] = chain
        report['orchestrators'].append(row)
    done = sorted(ROWS.glob('full_*.json'))
    valid = [p for p in done if (ROWS / f'{p.stem}.sha256').is_file()]
    attempts = [json.loads(line) for line in (OUT / 'attempts.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    full = [a for a in attempts if a.get('kind') == 'full']
    ended = [a for a in full if a['event'] == 'end']
    plan_rows, plan_runs = 123, 615
    report['progress'] = {'finished_rows': len(valid), 'expected_rows': plan_rows, 'finished_q_runs': len(valid) * 5, 'expected_q_runs': plan_runs, 'started_attempts': sum(a['event'] == 'start' for a in full), 'ended_attempts': len(ended), 'failed_attempts': sum(not a.get('ok') for a in ended), 'mean_seconds_per_finished_job': round(sum(a['seconds'] for a in ended if a.get('ok')) / max(1, sum(1 for a in ended if a.get('ok'))), 1)}
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
