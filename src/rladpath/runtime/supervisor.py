"""Operational supervisor for one worker process tree (successor of the locked scripts/rl_goal_a_v3_worker.py).

Same call shape and output files as the historical run_observed(); differences:
  - identity: the spawned PID, the executing PID (from the terminal event) and every descendant are tracked by
    (PID, creation time); a terminal event is accepted only if it carries this job's token AND comes from a job member
    (or a younger child of one). Anything else is rejected and recorded, never trusted.
  - resources: the memory guard and heartbeats use the sampled sum over the job tree (see process_tree.MEMORY_MEASURE).
    Samples with unreadable members are counted as incomplete, not reported as zero.
  - stopping: timeout / cancel / memory guard / leftover children stop the whole tree with bounded waits, escalate to
    kill, and record survivors (expected empty).
  - evidence: the result separates what was observed (exit code, accepted event, guard action) from the classification.
Historical research callers (research_smoke.py, rl_goal_a_v3_runner.py) are locked and still import the old worker;
new operational callers should import run_supervised (alias run_observed) from here.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

import psutil

from .process_tree import MEMORY_MEASURE, JobTree

WRAPPER = Path(__file__).resolve().with_name('event_wrapper.py')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write_json(path, value):
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _phase(phase_dir, pids):
    """Latest phase written as phase_current_<pid>.json by any job process (spawned or executing PID)."""
    if phase_dir is None:
        return None
    best = None
    for pid in pids:
        path = Path(phase_dir) / f'phase_current_{pid}.json'
        try:
            stamp = path.stat().st_mtime
            phase = json.loads(path.read_text(encoding='utf-8')).get('phase')
        except (OSError, ValueError, AttributeError):
            continue
        if best is None or stamp >= best[0]:
            best = (stamp, phase)
    return best[1] if best else None


def accept_terminal_event(raw, token, tree):
    """(event or None, rejection reason or None). Pure check; used by tests with forged events."""
    if raw is None:
        return None, 'absent'
    if not isinstance(raw, dict) or raw.get('event') not in ('completed', 'system_exit', 'python_exception'):
        return None, 'malformed'
    if not isinstance(raw.get('token'), str) or not secrets.compare_digest(raw['token'], token):
        return None, 'token_mismatch'
    pid, ppid, created = raw.get('pid'), raw.get('ppid'), raw.get('create_time')
    if tree.contains(pid, created):
        return raw, None
    if tree.is_child_of_member(pid, ppid, created):
        return raw, None
    return None, 'process_not_in_job'


def run_supervised(command, attempt_dir, *, timeout_seconds, memory_limit_bytes, poll_interval=.25, heartbeat_interval=1.0,
                   termination_request=None, phase_dir=None, cancel_event=None, on_start=None, on_finish=None,
                   extra_env=None, heartbeat_callback=None, stop_grace_seconds=5.0):
    attempt = Path(attempt_dir)
    attempt.mkdir(parents=True, exist_ok=False)
    stdout_path, stderr_path = attempt / 'stdout.log', attempt / 'stderr.log'
    terminal_path = attempt.resolve() / 'terminal_event.json'
    token = secrets.token_hex(16)
    env = os.environ.copy()
    env.update({'PYTHONUNBUFFERED': '1', 'PYTHONFAULTHANDLER': '1',
                'RLADPATH_JOB_TERMINAL_EVENT': str(terminal_path), 'RLADPATH_JOB_TOKEN': token})
    if extra_env:
        env.update(extra_env)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    started_at, started = _now(), time.monotonic()
    reason = actor = None
    guard_action = tree_stop = None
    peak = 0
    last_phase = last_heartbeat = None
    samples = incomplete = 0
    next_heartbeat = 0.0
    process = tree = None
    with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr, \
            (attempt / 'heartbeat.jsonl').open('x', encoding='utf-8') as heartbeat:
        try:
            wrapped = [command[0], '-u', '-X', 'faulthandler', str(WRAPPER), *command[1:]]
            process = subprocess.Popen(wrapped, stdout=stdout, stderr=stderr, env=env, creationflags=flags)
            try:
                tree = JobTree(process.pid)
            except psutil.NoSuchProcess:
                tree = None  # exited before it could be observed; exit code and event are still read below
            if on_start:
                on_start(process)
            while tree is not None and process.poll() is None:
                elapsed = time.monotonic() - started
                sample = tree.sample()
                samples += 1
                incomplete += 0 if sample['complete'] else 1
                peak = max(peak, sample['peak_sum_bytes'])
                pids = [m['pid'] for m in tree.members_seen()]
                last_phase = _phase(phase_dir, pids) or last_phase
                if elapsed >= next_heartbeat:
                    last_heartbeat = {'time': _now(), 'elapsed_seconds': elapsed, 'spawned_pid': process.pid,
                                      'job_pids': pids, 'phase': last_phase, **sample, 'peak_tree_bytes': peak,
                                      'available_bytes': psutil.virtual_memory().available}
                    heartbeat.write(json.dumps(last_heartbeat) + '\n')
                    heartbeat.flush()
                    if heartbeat_callback:
                        heartbeat_callback(last_heartbeat)
                    next_heartbeat = elapsed + heartbeat_interval
                if cancel_event is not None and cancel_event.is_set():
                    reason, actor = 'external_termination', 'orchestrator_cancel_event'
                elif termination_request is not None and Path(termination_request).exists():
                    requested = json.loads(Path(termination_request).read_text(encoding='utf-8'))
                    if requested.get('reason') not in ('external_termination', 'memory_guard') or not requested.get('actor'):
                        raise ValueError('unrecognized termination request')
                    reason, actor = requested['reason'], requested['actor']
                elif peak >= memory_limit_bytes:
                    reason, actor = 'memory_guard', 'supervisor_tree_memory_guard'
                elif elapsed >= timeout_seconds:
                    reason, actor = 'timeout', 'supervisor_timeout_guard'
                if reason:
                    guard_action = {'reason': reason, 'actor': actor, 'time_utc': _now(), 'elapsed_seconds': elapsed,
                                    'peak_tree_bytes': peak, 'memory_limit_bytes': memory_limit_bytes,
                                    'timeout_seconds': timeout_seconds}
                    _write_json(attempt / 'termination_marker.json', {**guard_action, 'pid': process.pid})
                    tree_stop = tree.stop(stop_grace_seconds)
                    break
                time.sleep(poll_interval)
            try:
                code = process.wait(timeout=stop_grace_seconds)
            except subprocess.TimeoutExpired:
                process.kill()
                code = process.wait(timeout=stop_grace_seconds)
        except BaseException:
            if process is not None and process.poll() is None:
                if not (attempt / 'termination_marker.json').exists():
                    _write_json(attempt / 'termination_marker.json', {'reason': 'external_termination',
                                                                      'actor': 'supervisor_exception_cleanup', 'pid': process.pid})
                if tree is not None:
                    tree.stop(stop_grace_seconds)
                else:
                    process.kill()
                process.wait(timeout=stop_grace_seconds)
            raise
        finally:
            if process is not None and on_finish:
                on_finish(process)
    # children left behind after the spawned process ended (e.g. a detached grandchild) belong to the job: stop them
    leftover_stop = tree.stop(stop_grace_seconds) if tree is not None else None
    try:
        raw = json.loads(terminal_path.read_text(encoding='utf-8')) if terminal_path.is_file() else None
    except (OSError, ValueError):
        raw = {'unreadable': True}
    terminal, rejected = (accept_terminal_event(raw, token, tree) if tree is not None
                          else (None, 'process_exited_before_observation' if raw is not None else 'absent'))
    if reason is not None:
        basis = 'guard_action'
    elif terminal and terminal['event'] == 'completed' and code == 0:
        reason, basis = 'completed', 'terminal_event+exit_code'
    elif terminal and terminal['event'] == 'python_exception' and code != 0:
        reason, basis = 'python_exception', 'terminal_event+exit_code'
    elif terminal and terminal['event'] == 'system_exit' and terminal.get('code') == code and code != 0:
        reason, basis = 'nonzero_exit', 'terminal_event+exit_code'
    else:
        reason, basis = 'unknown', 'exit_code_only'  # no accepted event: nothing is inferred about who ended it
    executing = terminal['pid'] if terminal else None
    result = {'command': list(command), 'pid': process.pid,
              'process_created': tree.root_create_time if tree is not None else None,
              'process_identity': {'spawned_pid': process.pid, 'executing_pid_from_event': executing,
                                   'members_seen': tree.members_seen() if tree is not None else []},
              'started_at_utc': started_at, 'ended_at_utc': _now(), 'elapsed_seconds': time.monotonic() - started,
              'phase_last': _phase(phase_dir, [process.pid] + ([executing] if executing else [])) or last_phase,
              'peak_rss_bytes': peak, 'memory_measure': MEMORY_MEASURE,
              'monitoring': {'samples': samples, 'incomplete_samples': incomplete},
              'exit_code': code, 'termination_source': reason, 'termination_basis': basis,
              'guard_action': guard_action, 'tree_stop': tree_stop, 'leftover_stop': leftover_stop,
              'terminal_event': terminal, 'terminal_event_rejected': rejected if raw is not None else None,
              'last_heartbeat': last_heartbeat, 'stdout': str(stdout_path), 'stderr': str(stderr_path)}
    _write_json(attempt / 'process_exit.json', result)
    return result


run_observed = run_supervised  # drop-in name for operational callers
