"""Observe one worker without changing the scientific computation."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time

import psutil


def _now():
    return datetime.now(timezone.utc).isoformat()


def _phase(phase_dir, pid):
    if phase_dir is None:
        return None
    path = Path(phase_dir) / f'phase_current_{pid}.json'
    try:
        return json.loads(path.read_text(encoding='utf-8')).get('phase')
    except (OSError, ValueError, KeyError):
        return None


def _marker(path, *, reason, actor, pid):
    temporary = path.with_suffix('.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump({'reason': reason, 'actor': actor, 'pid': pid, 'time_utc': _now()}, stream, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def run_observed(command, attempt_dir, *, timeout_seconds, memory_limit_bytes,
                 poll_interval=.25, heartbeat_interval=1.0, termination_request=None, phase_dir=None,
                 cancel_event=None, on_start=None, on_finish=None, extra_env=None, heartbeat_callback=None):
    attempt = Path(attempt_dir)
    attempt.mkdir(parents=True, exist_ok=False)
    stdout_path, stderr_path = attempt / 'stdout.log', attempt / 'stderr.log'
    started_at, started = _now(), time.monotonic()
    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'
    env['PYTHONFAULTHANDLER'] = '1'
    terminal_path = attempt.resolve() / 'terminal_event.json'
    env['GOAL_A_V3_TERMINAL_EVENT'] = str(terminal_path)
    if extra_env:
        env.update(extra_env)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    reason, peak, last_phase, process, last_heartbeat = None, 0, None, None, None
    next_heartbeat = 0.0
    with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr, \
            (attempt / 'heartbeat.jsonl').open('x', encoding='utf-8') as heartbeat:
        try:
            wrapper = Path(__file__).resolve().with_name('rl_goal_a_v3_event_wrapper.py')
            wrapped = [command[0], '-u', '-X', 'faulthandler', str(wrapper), *command[1:]]
            process = subprocess.Popen(wrapped, stdout=stdout, stderr=stderr, env=env, creationflags=flags)
            if on_start:
                on_start(process)
            observed = psutil.Process(process.pid)
            created = observed.create_time()
            while process.poll() is None:
                elapsed = time.monotonic() - started
                try:
                    memory = observed.memory_info()
                    rss = memory.rss
                    peak = max(peak, rss, getattr(memory, 'peak_wset', rss))
                except psutil.NoSuchProcess:
                    break
                last_phase = _phase(phase_dir, process.pid) or last_phase
                if elapsed >= next_heartbeat:
                    sample = {'time': _now(), 'elapsed_seconds': elapsed, 'pid': process.pid,
                              'phase': last_phase, 'rss_bytes': rss, 'peak_rss_bytes': peak,
                              'available_bytes': psutil.virtual_memory().available}
                    heartbeat.write(json.dumps(sample) + '\n')
                    heartbeat.flush()
                    last_heartbeat = sample
                    if heartbeat_callback:
                        heartbeat_callback(sample)
                    next_heartbeat = elapsed + heartbeat_interval
                if cancel_event is not None and cancel_event.is_set():
                    reason = 'external_termination'
                    actor = 'orchestrator_cancel_event'
                elif termination_request is not None and Path(termination_request).exists():
                    requested = json.loads(Path(termination_request).read_text(encoding='utf-8'))
                    if requested.get('reason') not in ('external_termination', 'memory_guard') or not requested.get('actor'):
                        raise ValueError('unrecognized termination request')
                    reason, actor = requested['reason'], requested['actor']
                elif peak >= memory_limit_bytes:
                    reason = 'memory_guard'
                    actor = 'observed_worker_memory_guard'
                elif elapsed >= timeout_seconds:
                    reason = 'timeout'
                    actor = 'observed_worker_timeout_guard'
                if reason:
                    _marker(attempt / 'termination_marker.json', reason=reason, actor=actor, pid=process.pid)
                    process.terminate()
                    break
                time.sleep(poll_interval)
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if not (attempt / 'termination_marker.json').exists():
                    _marker(attempt / 'termination_marker.json', reason='unknown', actor='wait_cleanup', pid=process.pid)
                process.kill()
                code = process.wait()
        except BaseException:
            if process is not None and process.poll() is None:
                if not (attempt / 'termination_marker.json').exists():
                    _marker(attempt / 'termination_marker.json', reason='external_termination', actor='observer_exception_cleanup', pid=process.pid)
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            raise
        finally:
            if process is not None and on_finish:
                on_finish(process)
    terminal = None
    if terminal_path.is_file():
        try:
            terminal = json.loads(terminal_path.read_text(encoding='utf-8'))
            if terminal.get('pid') != process.pid:
                terminal = None
        except (OSError, ValueError):
            terminal = None
    if reason is None:
        if terminal and terminal.get('event') == 'completed' and code == 0:
            reason = 'completed'
        elif terminal and terminal.get('event') == 'python_exception' and code != 0:
            reason = 'python_exception'
        elif terminal and terminal.get('event') == 'system_exit' and terminal.get('code') == code and code != 0:
            reason = 'nonzero_exit'
        else:
            reason = 'unknown'
    result = {'command': list(command), 'pid': process.pid, 'process_created': created,
              'started_at_utc': started_at, 'ended_at_utc': _now(), 'elapsed_seconds': time.monotonic() - started,
              'phase_last': _phase(phase_dir, process.pid) or last_phase, 'peak_rss_bytes': peak,
              'exit_code': code, 'termination_source': reason, 'terminal_event': terminal,
              'last_heartbeat': last_heartbeat, 'stdout': str(stdout_path), 'stderr': str(stderr_path)}
    temporary = attempt / 'process_exit.json.tmp'
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, attempt / 'process_exit.json')
    return result
