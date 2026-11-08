"""Deadline stop for the proposal_alignment_final_v1 runner. Started by Windows Task Scheduler, not by Claude.

    python scripts/r3_probes/proposal_deadline_watchdog.py drain    11:20 +0700: refuse new jobs until 11:28, keep the orchestrator
    python scripts/r3_probes/proposal_deadline_watchdog.py stop     11:28 +0700: stop the orchestrator, then the workers still running
    python scripts/r3_probes/proposal_deadline_watchdog.py verify   11:30 +0700: confirm nothing is alive, check every row SHA, integrity after

Why `drain` keeps the orchestrator: a worker writes its own row (.tmp, os.replace, .sha256) before it exits; the orchestrator only
records the end event and retries. Keeping it alive keeps that record. The runner cannot be told to stop issuing jobs (no hook,
and its source is locked), so from 11:20 every worker STARTED after the drain time is stopped at once, before it can write
anything, and logged as DEADLINE_REFUSED. The orchestrator counts it as a failed attempt, retries once, then lists it as failed and
waits for the jobs that started before 11:20. Their results are kept and recorded by the orchestrator as usual.

A process is touched only if its identity is proven: the orchestrator by runner.lock (PID + start time) and a command line holding
`proposal_alignment_runner.py`; a worker by a command line holding `proposal_alignment_runner.py job`. No other python.exe is touched.
Finished rows and their .sha256 markers are never changed. A job stopped here is recorded as INTERRUPTED_BY_DEADLINE in
attempts.jsonl and deadline_stop.json; a half-written .tmp row is renamed *.tmp.interrupted_by_deadline and never read.
Every call is idempotent and appends to deadline_stop.log.
"""
import hashlib
import json
from pathlib import Path
import sys
import time

import psutil

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
ROWS = OUT / 'run_rows'
LOCK = OUT / 'runner.lock'
REPORT = OUT / 'deadline_stop.json'
MARK = 'proposal_alignment_runner.py'


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%S%z')


def log(text):
    with open(OUT / 'deadline_stop.log', 'a', encoding='utf-8') as handle:
        handle.write(f'{now()} {text}\n')


def report():
    return json.loads(REPORT.read_text(encoding='utf-8')) if REPORT.exists() else {'deadline': '2026-11-06T11:30:00+0700', 'drain_at': '2026-11-06T11:20:00+0700', 'stop_at': '2026-11-06T11:28:00+0700', 'events': []}


def save(body):
    REPORT.write_text(json.dumps(body, indent=1), encoding='utf-8')


def cmdline(proc):
    try:
        return ' '.join(proc.cmdline())
    except psutil.Error:
        return ''


def workers():
    out = []
    for proc in psutil.process_iter():
        line = cmdline(proc)
        if MARK in line and ' job ' in line:
            parts = line.split()
            i = parts.index('job')
            out.append((proc, {'pid': proc.pid, 'kind': parts[i + 1], 'manifest': int(parts[i + 2]), 'entry': parts[i + 3]}))
    return out


def orchestrator():
    if not LOCK.exists():
        return None, None
    held = json.loads(LOCK.read_text(encoding='utf-8'))
    try:
        proc = psutil.Process(held['pid'])
        if abs(proc.create_time() - held['created']) < 1.0 and MARK in cmdline(proc) and ' job ' not in cmdline(proc):
            return proc, held
    except psutil.Error:
        pass
    return None, held


def row_done(kind, manifest, entry):
    path = ROWS / f'{kind}_{manifest}_{entry}.json'
    marker = ROWS / f'{path.stem}.sha256'
    try:
        return marker.read_text(encoding='utf-8') == hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return False


def attempt(entry):
    with open(OUT / 'attempts.jsonl', 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(entry) + '\n')


DRAIN_AT = time.mktime(time.strptime('2026-11-06 11:20:00', '%Y-%m-%d %H:%M:%S'))   # local time of this machine, +07:00
STOP_AT = time.mktime(time.strptime('2026-11-06 11:28:00', '%Y-%m-%d %H:%M:%S'))


def drain(until=STOP_AT, since=DRAIN_AT, dry=False):
    """Until `until`: stop at once every worker of this run created at or after `since`. The orchestrator is left running."""
    body = report()
    refused, kept = [], {w['pid'] for _, w in workers()}
    log(f'drain: start; workers started before the drain keep running: {sorted(kept)}')
    while time.time() < until:
        for proc, info in workers():
            try:
                created = proc.create_time()
            except psutil.Error:
                continue
            if created < since:
                continue
            if dry:
                refused.append({**info, 'would_refuse': True})
                continue
            try:
                proc.kill()
                proc.wait(10)
            except psutil.Error:
                pass
            info.update(created=created, status='DEADLINE_REFUSED', at=now())
            refused.append(info)
            attempt({'event': 'deadline_refused', 'kind': info['kind'], 'manifest': info['manifest'], 'entry': info['entry'], 'pid': info['pid'], 'at': now()})
            log(f"drain: refused new worker {info['pid']} {info['kind']} {info['manifest']} {info['entry']}")
        if dry:
            break
        time.sleep(0.5)
    body['events'].append({'at': now(), 'step': 'drain', 'mode': 'refuse_new_jobs_keep_orchestrator', 'refused': refused})
    if not dry:
        save(body)
    return refused


def stop():
    body = report()
    proc, _ = orchestrator()
    if proc is not None:            # first the orchestrator, so it cannot start or retry anything
        proc.kill()
        proc.wait(30)
        attempt({'event': 'runner_stopped_by_deadline', 'pid': proc.pid, 'at': now()})
        log(f'stop: orchestrator {proc.pid} stopped')
        body['events'].append({'at': now(), 'step': 'stop_orchestrator', 'pid': proc.pid})
    stopped = []
    for proc, info in workers():
        try:
            proc.kill()
            proc.wait(30)
        except psutil.Error:
            pass
        info['row_complete_after_stop'] = row_done(info['kind'], info['manifest'], info['entry'])
        info['status'] = 'COMPLETED_BEFORE_STOP' if info['row_complete_after_stop'] else 'INTERRUPTED_BY_DEADLINE'
        if info['status'] == 'INTERRUPTED_BY_DEADLINE':
            attempt({'event': 'end', 'kind': info['kind'], 'manifest': info['manifest'], 'entry': info['entry'], 'code': None, 'ok': False, 'status': 'INTERRUPTED_BY_DEADLINE', 'at': now()})
        stopped.append(info)
        log(f"stop: worker {info['pid']} {info['kind']} {info['manifest']} {info['entry']} -> {info['status']}")
    partial = []
    for half in ROWS.glob('*.tmp'):
        target = half.with_name(half.name + '.interrupted_by_deadline')
        half.rename(target)
        partial.append(target.name)
        log(f'stop: partial row {half.name} renamed, never read')
    body['events'].append({'at': now(), 'step': 'stop', 'workers': stopped, 'partial_rows_renamed': partial})
    save(body)


def verify():
    """No live process of this run; every row file checked against its marker; integrity after against the before snapshot."""
    import subprocess
    body = report()
    proc, held = orchestrator()
    alive = [w for _, w in workers()]
    sha = {}
    for path in sorted(ROWS.glob('*.json')):
        kind, manifest, entry = path.name[:-5].split('_', 2)
        sha[path.name] = 'match' if row_done(kind, manifest, entry) else 'MISMATCH_OR_NO_MARKER'
    count = lambda k: sum(1 for n, v in sha.items() if n.startswith(k + '_') and v == 'match')  # noqa: E731
    integrity = subprocess.run([sys.executable, str(ROOT / 'scripts/r3_probes/proposal_alignment_integrity.py'), 'after'], cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', timeout=840)
    after = json.loads((OUT / 'integrity_after.json').read_text(encoding='utf-8')).get('comparison', {}) if integrity.returncode == 0 else None
    body['verified'] = {'at': now(), 'orchestrator_alive': proc is not None, 'workers_alive': alive, 'stopped': proc is None and not alive,
                        'row_sha': {'checked': len(sha), 'mismatch': sorted(n for n, v in sha.items() if v != 'match')},
                        'full_rows_complete': count('full'), 'full_rows_expected': 123, 'small_rows_complete': count('small'), 'idle_rows_complete': count('idle'),
                        'partial_rows_never_read': sorted(p.name for p in ROWS.glob('*.interrupted_by_deadline')),
                        'integrity_after': {'exit': integrity.returncode, 'changed_or_missing': (after or {}).get('changed_or_missing'), 'added_count': len((after or {}).get('added', []) or []),
                                            'head_unchanged': (after or {}).get('head_unchanged')}}
    save(body)
    log(f"verify: stopped={body['verified']['stopped']} full rows {count('full')}/123 sha mismatches {len(body['verified']['row_sha']['mismatch'])} integrity exit {integrity.returncode} alive={alive}")


if __name__ == '__main__':
    {'drain': drain, 'stop': stop, 'verify': verify, 'dry': lambda: print(json.dumps(drain(until=time.time() + 30, since=time.time() - 3600, dry=True)))}[sys.argv[1]]()
