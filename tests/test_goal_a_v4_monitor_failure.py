"""Demo-worker monitor (grounded_v4_api._spawn_worker.watch) when supervision itself fails.

Real processes, no RL: the worker command is replaced by a parent that starts a waiting child. Each test tags its
processes; the fixture KILLS any tagged survivor itself (so a red test leaves no orphan) and then fails the test.
Production limits are not changed; tests patch the module constants per test.
"""
import json
import logging
import subprocess
import sys
import threading
import time
import uuid

import psutil
import pytest

from rladpath.api import grounded_v4_api as api
from rladpath.runtime import process_tree


def _parent(tag, child='import time; time.sleep(60)'):
    code = ('import subprocess, sys, time\n'
            f'c = subprocess.Popen([sys.executable, "-c", {child!r}, "{tag}"])\n'
            'print(c.pid, flush=True)\n'
            'time.sleep(60)')
    return lambda request: [sys.executable, '-c', code, tag]


def _tagged(tag):
    return [p for p in psutil.process_iter(['cmdline']) if tag in ' '.join(p.info['cmdline'] or [])]


@pytest.fixture
def env(tmp_path, monkeypatch):
    tag = f'a1m-{uuid.uuid4().hex}'
    store = tmp_path / 'store'
    monkeypatch.setattr(api, '_store_root', lambda: store)
    monkeypatch.setattr(api, 'POLL_SECONDS', .05)
    monkeypatch.setattr(api, 'STOP_GRACE_SECONDS', 2.0)
    monkeypatch.setattr(api, '_WORKERS', {})
    monkeypatch.setattr(api, '_TREES', {})
    threads = []
    real_thread = threading.Thread

    class Recorded(real_thread):
        def start(self):
            threads.append(self)
            super().start()
    monkeypatch.setattr(api.threading, 'Thread', Recorded)
    directory = store / 'jobs' / uuid.uuid4().hex
    directory.mkdir(parents=True)
    (directory / 'request.json').write_text(json.dumps({'cache_key': 'k' * 64}), encoding='utf-8')
    yield {'dir': directory, 'tag': tag, 'threads': threads, 'store': store}
    for t in threads:
        t.join(timeout=15)
    left = _tagged(tag)
    for p in left:  # independent cleanup: never leave an orphan, even when the test is red
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(left, timeout=10)
    assert not left, f'orphans had to be killed by the fixture: {[p.pid for p in left]}'


def _child(directory):
    for _ in range(200):
        out = (directory / 'stdout.log').read_text() if (directory / 'stdout.log').exists() else ''
        if out.strip():
            return int(out.split()[0])
        time.sleep(.05)
    raise AssertionError('child pid not printed')


def _join(env):
    for t in env['threads']:
        t.join(timeout=20)
        assert not t.is_alive(), 'monitor thread did not finish'


def _gone(pid):
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


def _failing_tree(after, exc=RuntimeError('injected sample failure')):
    class FailingTree(process_tree.JobTree):
        calls = 0

        def sample(self):
            FailingTree.calls += 1
            if FailingTree.calls > after:
                raise exc
            return super().sample()
    return FailingTree


# ---------- a. sampling fails ----------
def test_sample_failure_stops_tree_records_error_and_keeps_track(env, monkeypatch):
    monkeypatch.setattr(api, 'JobTree', _failing_tree(after=3))
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    _join(env)
    error = json.loads((env['dir'] / 'error.json').read_text())
    assert error['code'] == 'monitoring_failed'
    failure = json.loads((env['dir'] / 'monitor_failure.json').read_text())
    assert failure['exception_type'] == 'RuntimeError' and 'injected sample failure' in failure['traceback']
    assert child in failure['tree_stop']['requested'] and failure['tree_stop']['survivors'] == []
    assert _gone(child)
    assert env['dir'].name not in api._WORKERS  # removed only because the stop was confirmed
    assert api.status(env['dir'].name)['status'] == 'failed'
    assert not (env['store'] / 'cache').exists()


# ---------- b. writing state fails (guard marker) ----------
def test_state_write_failure_still_stops_tree(env, monkeypatch):
    real = api._write_json

    def flaky(path, value):
        if path.name == 'termination.json':
            raise OSError('injected state write failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', flaky)
    monkeypatch.setattr(api, 'TIMEOUT_SECONDS', .4)
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    _join(env)
    assert _gone(child)
    failure = json.loads((env['dir'] / 'monitor_failure.json').read_text())
    assert 'injected state write failure' in failure['traceback'] and failure['tree_stop']['survivors'] == []
    assert json.loads((env['dir'] / 'error.json').read_text())['code'] == 'monitoring_failed'


# ---------- c. writing the error record fails too ----------
def test_error_record_write_failure_falls_back_to_log_and_still_stops(env, monkeypatch, caplog):
    real = api._write_json

    def broken(path, value):
        if path.name in ('error.json', 'monitor_failure.json'):
            raise OSError('injected error-record failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', broken)
    monkeypatch.setattr(api, 'JobTree', _failing_tree(after=2))
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    caplog.set_level(logging.ERROR, logger='rladpath.grounded_v4')
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    _join(env)
    assert _gone(child)
    text = caplog.text
    assert 'monitoring_failed' in text and 'injected sample failure' in text and 'injected error-record failure' in text
    assert env['dir'].name not in api._WORKERS


# ---------- terminate not enough -> kill ----------
def test_terminate_ignored_escalates_to_kill(env, monkeypatch):
    monkeypatch.setattr(psutil.Process, 'terminate', lambda self: None)  # simulate a process that ignores terminate
    monkeypatch.setattr(api, 'JobTree', _failing_tree(after=2))
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    _join(env)
    failure = json.loads((env['dir'] / 'monitor_failure.json').read_text())
    assert child in failure['tree_stop']['killed'] and failure['tree_stop']['survivors'] == []
    assert _gone(child)


# ---------- survivor -> stays registered, shutdown can still clean it ----------
def test_survivor_is_kept_and_cleaned_by_shutdown(env, monkeypatch):
    monkeypatch.setattr(api, 'JobTree', _failing_tree(after=2))
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    # In a Windows venv the printed child is a launcher whose real interpreter is its own child; the launcher exits when
    # that interpreter dies, so the whole child subtree must resist for a survivor to exist.
    resist = {child, *(p.pid for p in psutil.Process(child).children(recursive=True))}
    real_terminate, real_kill = psutil.Process.terminate, psutil.Process.kill
    with monkeypatch.context() as m:  # the child subtree resists both signals during the monitor's stop
        m.setattr(psutil.Process, 'terminate', lambda self: None if self.pid in resist else real_terminate(self))
        m.setattr(psutil.Process, 'kill', lambda self: None if self.pid in resist else real_kill(self))
        _join(env)
    failure = json.loads((env['dir'] / 'monitor_failure.json').read_text())
    assert failure['tree_stop']['survivors'] == sorted(resist) and not _gone(child)
    assert env['dir'].name in api._WORKERS and env['dir'].name in api._TREES  # not forgotten
    assert json.loads((env['dir'] / 'error.json').read_text())['survivors'] == sorted(resist)
    assert api.status(env['dir'].name)['status'] == 'failed'  # never reported as running
    api.stop_workers_on_shutdown()  # spawned process already gone; the surviving subtree must still be found
    assert all(_gone(pid) for pid in resist)
    stop = json.loads((env['dir'] / 'shutdown_stop.json').read_text())
    assert resist <= set(stop['tree_stop']['requested']) and stop['tree_stop']['survivors'] == []
    assert env['dir'].name not in api._WORKERS


# ---------- processes outside the job are untouched ----------
def test_process_outside_job_is_not_stopped(env, monkeypatch):
    outsider = psutil.Popen([sys.executable, '-c', 'import time; time.sleep(60)', env['tag']])
    try:
        monkeypatch.setattr(api, 'JobTree', _failing_tree(after=2))
        monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
        api._spawn_worker(env['dir'])
        child = _child(env['dir'])
        _join(env)
        assert _gone(child) and outsider.is_running() and outsider.status() != psutil.STATUS_ZOMBIE
    finally:
        outsider.kill()
        outsider.wait(10)


# ---------- normal behaviour unchanged ----------
def test_success_publishes_complete_cache_only(env, monkeypatch):
    key = 'c' * 64
    # a result of the current demo contract (fixed H=8); _cached refuses entries without it
    result = {'cache_key': key, 'status': 'complete', 'witness': [], 'horizon': 8, 'demo_contract_version': api.DEMO_CONTRACT_VERSION,
              'method_set_contract': api.METHOD_SET_CONTRACT, 'q_policy_contract': api.Q_POLICY_CONTRACT,
              'verification_contract': api.VERIFICATION_CONTRACT, 'choke_verification': {'verificationContract': api.VERIFICATION_CONTRACT, 'horizon': 8}}
    (env['dir'] / 'request.json').write_text(json.dumps({'cache_key': key}), encoding='utf-8')
    (env['dir'] / 'result.json').write_text(json.dumps(result), encoding='utf-8')
    (env['dir'] / 'result.sha256.json').write_text(json.dumps({'sha256': api._object_digest(result)}), encoding='utf-8')
    monkeypatch.setattr(api, '_worker_command', lambda request: [sys.executable, '-c', 'pass', env['tag']])
    api._spawn_worker(env['dir'])
    _join(env)
    assert json.loads((env['dir'] / 'exit.json').read_text())['termination_source'] == 'completed'
    assert api._cached(key) == result
    assert not (env['dir'] / 'error.json').exists() and env['dir'].name not in api._WORKERS
    assert [p.name for p in (env['store'] / 'cache').iterdir()] == [key]  # no staging leftovers


def test_cache_publish_failure_leaves_no_partial_cache(env, monkeypatch):
    key = 'd' * 64
    result = {'cache_key': key, 'status': 'complete', 'witness': []}
    (env['dir'] / 'request.json').write_text(json.dumps({'cache_key': key}), encoding='utf-8')
    (env['dir'] / 'result.json').write_text(json.dumps(result), encoding='utf-8')
    (env['dir'] / 'result.sha256.json').write_text(json.dumps({'sha256': api._object_digest(result)}), encoding='utf-8')
    real = api._write_json

    def fail_sha(path, value):
        if path.name == 'result.sha256.json' and 'cache' in path.parts:
            raise OSError('injected cache write failure')
        return real(path, value)
    monkeypatch.setattr(api, '_write_json', fail_sha)
    monkeypatch.setattr(api, '_worker_command', lambda request: [sys.executable, '-c', 'pass', env['tag']])
    api._spawn_worker(env['dir'])
    _join(env)
    assert api._cached(key) is None  # neither a cache entry nor a half-written one (which would be 'cache_corrupt')
    assert list((env['store'] / 'cache').iterdir()) == [] if (env['store'] / 'cache').exists() else True
    assert json.loads((env['dir'] / 'error.json').read_text())['code'] == 'monitoring_failed'


def test_timeout_memory_and_cancel_classification_unchanged(env, monkeypatch):
    monkeypatch.setattr(api, 'TIMEOUT_SECONDS', .4)
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    _join(env)
    record = json.loads((env['dir'] / 'exit.json').read_text())
    assert record['termination_source'] == 'timeout' and _gone(child)
    assert json.loads((env['dir'] / 'error.json').read_text())['code'] == 'timeout'
    assert not (env['dir'] / 'monitor_failure.json').exists()


def test_concurrent_shutdown_and_monitor_do_not_race(env, monkeypatch):
    monkeypatch.setattr(api, '_worker_command', _parent(env['tag']))
    api._spawn_worker(env['dir'])
    child = _child(env['dir'])
    errors = []

    def stop():
        try:
            api.stop_workers_on_shutdown()
        except Exception as error:  # noqa: BLE001
            errors.append(repr(error))
    callers = [threading.Thread(target=stop) for _ in range(3)]
    for c in callers:
        c.start()
    for c in callers:
        c.join(30)
    _join(env)
    assert errors == []
    assert json.loads((env['dir'] / 'exit.json').read_text())['termination_source'] == 'external_termination'
    assert _gone(child) and not (env['dir'] / 'monitor_failure.json').exists()
