"""Demo-worker supervision in grounded_v4_api: the guard must act on the whole job tree and leave no process behind.

The worker command is replaced by a small parent/child program (no RL). The parent holds almost nothing and its child
allocates 120 MB, which is the Windows-venv shape (launcher + real interpreter). Limits are patched per test only; the
production constants are asserted unchanged.
"""
import json
import sys
import time
import uuid

import psutil
import pytest

from rladpath.api import grounded_v4_api as api


def _program(tag, child_code):
    parent = ('import subprocess, sys, time\n'
              f'c = subprocess.Popen([sys.executable, "-c", {child_code!r}, "{tag}"])\n'
              'print(c.pid, flush=True)\n'
              'time.sleep(60)')
    return lambda request: [sys.executable, '-c', parent, tag]


def _wait_exit(directory, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if (directory / 'exit.json').is_file():
            return json.loads((directory / 'exit.json').read_text(encoding='utf-8'))
        time.sleep(.05)
    raise AssertionError('no exit.json')


@pytest.fixture
def job(tmp_path, monkeypatch):
    tag = f'a1w-{uuid.uuid4().hex}'
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path / 'store')
    directory = tmp_path / 'store' / 'jobs' / uuid.uuid4().hex
    directory.mkdir(parents=True)
    (directory / 'request.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(api, 'POLL_SECONDS', .05)
    monkeypatch.setattr(api, 'STOP_GRACE_SECONDS', 3.0)
    yield directory, tag
    end = time.time() + 10
    while time.time() < end:
        left = [p.pid for p in psutil.process_iter(['cmdline']) if tag in ' '.join(p.info['cmdline'] or [])]
        if not left:
            return
        time.sleep(.1)
    pytest.fail(f'orphan processes: {left}')


def _child_pid(directory):
    for _ in range(100):
        text = (directory / 'stdout.log').read_text() if (directory / 'stdout.log').exists() else ''
        if text.strip():
            return int(text.split()[0])
        time.sleep(.05)
    raise AssertionError('child pid not printed')


def test_production_limits_unchanged():
    assert api.MEMORY_LIMIT_BYTES == 3 * 1024 ** 3 and api.TIMEOUT_SECONDS == 1800


def test_memory_guard_fires_on_child_memory_and_stops_tree(job, monkeypatch):
    directory, tag = job
    monkeypatch.setattr(api, 'MEMORY_LIMIT_BYTES', 60_000_000)
    monkeypatch.setattr(api, '_worker_command', _program(tag, 'import time; b = bytearray(120_000_000); time.sleep(60)'))
    api._spawn_worker(directory)
    child = _child_pid(directory)
    record = _wait_exit(directory)
    assert record['termination_source'] == 'memory_guard'
    assert record['peak_rss_bytes'] >= 60_000_000 and record['guard_action']['memory_limit_bytes'] == 60_000_000
    assert child in record['tree_stop']['requested'] and record['tree_stop']['survivors'] == []
    assert child in [m['pid'] for m in record['process_identity']['members_seen']]
    assert 'double-count' in record['memory_measure']
    assert json.loads((directory / 'error.json').read_text())['code'] == 'memory_guard'


def test_timeout_stops_tree(job, monkeypatch):
    directory, tag = job
    monkeypatch.setattr(api, 'TIMEOUT_SECONDS', .5)
    monkeypatch.setattr(api, '_worker_command', _program(tag, 'import time; time.sleep(60)'))
    api._spawn_worker(directory)
    child = _child_pid(directory)
    record = _wait_exit(directory)
    assert record['termination_source'] == 'timeout'
    assert child in record['tree_stop']['requested'] and record['tree_stop']['survivors'] == []


def test_shutdown_cancel_stops_tree_and_is_attributed(job, monkeypatch):
    directory, tag = job
    monkeypatch.setattr(api, '_worker_command', _program(tag, 'import time; time.sleep(60)'))
    api._spawn_worker(directory)
    child = _child_pid(directory)
    api.stop_workers_on_shutdown()
    record = _wait_exit(directory)
    assert record['termination_source'] == 'external_termination'
    assert json.loads((directory / 'termination.json').read_text())['actor'] == 'api_shutdown'
    stop = json.loads((directory / 'shutdown_stop.json').read_text())
    assert child in stop['tree_stop']['requested'] and stop['tree_stop']['survivors'] == []
