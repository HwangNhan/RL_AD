"""Demo-worker START failures (grounded_v4_api.start_job -> _spawn_worker), complementing the monitor tests of R4.

Each phase of the start chain is made to fail: log files, Popen, JobTree, worker.json, monitor thread start, plus a
worker that exits during start and a shutdown that races a start. Real parent/child processes, no RL. The fixture kills
any tagged survivor itself (a red test leaves no orphan) and then fails. Production limits are not changed.
"""
import json
import logging
import sys
import threading
import time
import uuid

import psutil
import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_api as api
from rladpath.runtime import process_tree


def _parent(tag):
    code = ('import subprocess, sys, time\n'
            f'c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "{tag}"])\n'
            'print(c.pid, flush=True)\n'
            'time.sleep(60)')
    return lambda request: [sys.executable, '-c', code, tag]


def _tagged(tag):
    me = psutil.Process().pid
    return [p for p in psutil.process_iter(['cmdline']) if p.pid != me and tag in ' '.join(p.info['cmdline'] or [])]


def _gone(pid):
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


@pytest.fixture
def env(tmp_path, monkeypatch):
    from test_goal_a_v4_gpo import S, make_base
    tag = f'a1s-{uuid.uuid4().hex}'
    store = tmp_path / 'store'
    monkeypatch.setattr(api, '_store_root', lambda: store)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(api, '_dataset_path', lambda dataset: tmp_path / 'dataset.zip')
    monkeypatch.setattr(api, '_worker_command', _parent(tag))
    monkeypatch.setattr(api, 'POLL_SECONDS', .05)
    monkeypatch.setattr(api, 'STOP_GRACE_SECONDS', 2.0)
    for name, value in (('_WORKERS', {}), ('_TREES', {}), ('_ORPHANED', set()), ('_MONITOR_FAILED', {})):
        monkeypatch.setattr(api, name, value)
    if hasattr(api, '_STARTING'):
        monkeypatch.setattr(api, '_STARTING', set())
    if hasattr(api, '_SHUTTING_DOWN'):
        monkeypatch.setattr(api, '_SHUTTING_DOWN', [False])
    request = api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'])
    yield {'store': store, 'tag': tag, 'request': request}
    for t in [t for t in threading.enumerate() if t.name == 'v4-worker-monitor']:
        t.join(timeout=15)
    left = _tagged(tag)
    for p in left:  # independent cleanup, so a red test leaves no orphan
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(left, timeout=10)
    assert not left, f'orphans had to be killed by the fixture: {[p.pid for p in left]}'


def _start_fails(env):
    with pytest.raises(HTTPException) as e:
        api.start_job(env['request'])
    assert e.value.status_code == 500 and e.value.detail['code'] == 'worker_spawn_failed'
    jobs = list((env['store'] / 'jobs').iterdir())
    assert len(jobs) == 1
    return jobs[0]


def _assert_failed_record(job, phase, message):
    error = json.loads((job / 'error.json').read_text())
    assert error['code'] == 'worker_spawn_failed' and error['phase'] == phase
    detail = json.loads((job / 'spawn_failure.json').read_text())
    assert detail['phase'] == phase and message in detail['traceback']
    assert api.status(job.name)['status'] == 'failed'
    assert not (env_cache := job.parents[1] / 'cache').exists() or list(env_cache.iterdir()) == []
    return detail


def _wait_child(job):
    for _ in range(200):
        out = (job / 'stdout.log').read_text() if (job / 'stdout.log').exists() else ''
        if out.strip():
            return int(out.split()[0])
        time.sleep(.05)
    return None


# ---------- each phase of the start chain ----------
def test_popen_failure_records_phase_and_registers_nothing(env, monkeypatch):
    def refuse(*a, **k):
        raise OSError('injected popen failure')
    monkeypatch.setattr(api.subprocess, 'Popen', refuse)
    job = _start_fails(env)
    _assert_failed_record(job, 'popen', 'injected popen failure')
    assert not api._WORKERS and not api._ORPHANED


def test_job_tree_failure_stops_the_spawned_process(env, monkeypatch):
    seen = {}

    def broken(pid):
        seen['pid'] = pid
        time.sleep(.6)  # let the parent start its child first
        raise RuntimeError('injected job tree failure')
    monkeypatch.setattr(api, 'JobTree', broken)
    job = _start_fails(env)
    detail = _assert_failed_record(job, 'job_tree', 'injected job tree failure')
    assert _gone(seen['pid']) and detail['tree_confirmed'] is False  # descendants could not be enumerated by a tree
    assert detail['survivors'] == [] and not api._WORKERS


def test_worker_json_failure_stops_whole_tree(env, monkeypatch):
    real = api._write_json

    def flaky(path, value):
        if path.name == 'worker.json':
            time.sleep(.6)  # child exists by now
            raise OSError('injected worker.json failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', flaky)
    job = _start_fails(env)
    detail = _assert_failed_record(job, 'worker_json', 'injected worker.json failure')
    child = _wait_child(job)
    assert child is not None and child in detail['tree_stop']['requested'] and _gone(child)
    assert detail['tree_confirmed'] is True and detail['survivors'] == []
    assert not api._WORKERS and not api._TREES


def test_monitor_thread_start_failure_stops_tree_and_unregisters(env, monkeypatch):
    real_thread = threading.Thread

    class NoMonitor(real_thread):
        def start(self):
            if self.name == 'v4-worker-monitor':
                time.sleep(.6)
                raise RuntimeError('injected thread start failure')
            return super().start()
    monkeypatch.setattr(api.threading, 'Thread', NoMonitor)
    job = _start_fails(env)
    detail = _assert_failed_record(job, 'monitor_start', 'injected thread start failure')
    child = _wait_child(job)
    assert child in detail['tree_stop']['requested'] and _gone(child)
    assert not api._WORKERS and not api._TREES  # never left as 'running' without a monitor


def test_worker_exiting_during_start_is_a_recorded_failure(env, monkeypatch):
    monkeypatch.setattr(api, '_worker_command', lambda request: [sys.executable, '-c', 'pass', env['tag']])
    real_tree = process_tree.JobTree

    def late(pid):
        proc = psutil.Process(pid)
        proc.wait(10)  # the worker has already exited when observation starts
        return real_tree(pid)
    monkeypatch.setattr(api, 'JobTree', late)
    job = _start_fails(env)
    detail = _assert_failed_record(job, 'job_tree', 'NoSuchProcess')
    assert detail['exit_code'] == 0 and detail['survivors'] == [] and not api._WORKERS


# ---------- recording also fails ----------
def test_error_records_unwritable_falls_back_to_log(env, monkeypatch, caplog):
    real = api._write_json

    def broken(path, value):
        if path.name == 'worker.json':
            time.sleep(.6)
            raise OSError('injected worker.json failure')
        if path.name in ('error.json', 'spawn_failure.json'):
            raise OSError('injected error-record failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', broken)
    caplog.set_level(logging.ERROR, logger='rladpath.grounded_v4')
    with pytest.raises(HTTPException):
        api.start_job(env['request'])
    job = next((env['store'] / 'jobs').iterdir())
    child = _wait_child(job)
    assert child is not None and _gone(child)
    assert 'worker_spawn_failed' in caplog.text and 'injected worker.json failure' in caplog.text
    assert 'injected error-record failure' in caplog.text
    assert api.status(job.name)['status'] == 'failed'  # in-memory record, even without error.json


# ---------- survivor stays managed ----------
def test_start_failure_survivor_kept_and_cleaned_by_shutdown(env, monkeypatch):
    real = api._write_json
    resist = set()
    real_terminate, real_kill = psutil.Process.terminate, psutil.Process.kill

    def flaky(path, value):
        if path.name == 'worker.json':
            for _ in range(100):
                child = _wait_child(path.parent)
                if child:
                    break
            resist.update({child, *(p.pid for p in psutil.Process(child).children(recursive=True))})
            raise OSError('injected worker.json failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', flaky)
    with monkeypatch.context() as m:
        m.setattr(psutil.Process, 'terminate', lambda self: None if self.pid in resist else real_terminate(self))
        m.setattr(psutil.Process, 'kill', lambda self: None if self.pid in resist else real_kill(self))
        job = _start_fails(env)
    detail = json.loads((job / 'spawn_failure.json').read_text())
    assert detail['survivors'] == sorted(resist)
    assert job.name in api._WORKERS and job.name in api._TREES and job.name in api._ORPHANED
    assert api.status(job.name)['status'] == 'failed'
    api.stop_workers_on_shutdown()
    assert all(_gone(p) for p in resist) and job.name not in api._WORKERS


# ---------- lock and shutdown interplay ----------
def test_cleanup_does_not_hold_registry_lock_while_waiting(env, monkeypatch):
    held = []

    class Spy(process_tree.JobTree):
        def stop(self, grace_seconds=5.0):
            held.append(api._LOCK._is_owned())
            return super().stop(grace_seconds)
    real = api._write_json

    def flaky(path, value):
        if path.name == 'worker.json':
            raise OSError('injected worker.json failure')
        return real(path, value)
    monkeypatch.setattr(api, 'JobTree', Spy)
    monkeypatch.setattr(api, '_write_json', flaky)
    _start_fails(env)
    assert held == [False]


def test_shutdown_racing_a_start_leaves_no_process(env, monkeypatch):
    real = api._write_json
    started = threading.Event()

    def slow(path, value):
        if path.name == 'worker.json':
            started.set()
            time.sleep(.8)  # shutdown runs while the start is still in progress
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', slow)
    outcome = {}

    def start():
        try:
            outcome['result'] = api.start_job(env['request'])
        except HTTPException as error:
            outcome['error'] = error.detail
    t = threading.Thread(target=start)
    t.start()
    assert started.wait(10)
    api.stop_workers_on_shutdown()
    t.join(30)
    deadline = time.time() + 10
    while time.time() < deadline and _tagged(env['tag']):
        time.sleep(.1)
    assert not _tagged(env['tag'])
    assert outcome.get('error', {}).get('code') == 'worker_spawn_failed'
