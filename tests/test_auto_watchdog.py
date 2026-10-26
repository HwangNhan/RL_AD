"""The auto-run timeout is enforced by a supervising thread, not only when a browser polls the run."""
import json
import subprocess
import sys
import time
from time import perf_counter

import pytest

from rladpath.api import service as api

RUN = 'b' * 32


def sleeper():
    return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    (tmp_path / RUN).mkdir()
    yield tmp_path
    with api.V2_LOCK:
        entry = api.AUTO_PROCS.pop(RUN, None)
    if entry is not None and entry[0].poll() is None:
        entry[0].kill(); entry[0].wait(timeout=10)


def register(process, age_seconds):
    with api.V2_LOCK:
        api.AUTO_PROCS[RUN] = (process, perf_counter() - age_seconds)


def test_an_expired_worker_is_killed_and_the_verdict_is_persisted_atomically(runs):
    process = sleeper()
    register(process, api.AUTO_TIMEOUT_SECONDS + 5)
    assert api._enforce_auto_timeout(RUN) == 'killed'
    assert process.poll() is not None, 'the worker must not be left running (no orphan)'
    error = json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))
    assert error['code'] == 'timeout' and error['http'] == 504
    assert not list((runs / RUN).glob('*.tmp')), 'the verdict must be written atomically'


def test_a_result_committed_before_the_kill_is_never_overwritten(runs):
    (runs / RUN / 'result.json').write_text('{"analysis_level": "path_and_choke_point"}', encoding='utf-8')
    register(sleeper(), api.AUTO_TIMEOUT_SECONDS + 5)
    api._enforce_auto_timeout(RUN)
    assert not (runs / RUN / 'error.json').exists()
    assert json.loads((runs / RUN / 'result.json').read_text(encoding='utf-8'))['analysis_level'] == 'path_and_choke_point'


def test_a_worker_within_its_budget_is_left_alone(runs):
    process = sleeper()
    register(process, 1)
    assert api._enforce_auto_timeout(RUN) is None
    assert process.poll() is None and not (runs / RUN / 'error.json').exists()


def test_the_watchdog_enforces_the_timeout_without_any_status_request(runs, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_WATCHDOG_INTERVAL', 0.05)
    process = sleeper()
    register(process, api.AUTO_TIMEOUT_SECONDS + 5)
    api._ensure_auto_watchdog()
    deadline = time.monotonic() + 15
    while process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert process.poll() is not None, 'nobody polled, yet the watchdog must have stopped the worker'
    deadline = time.monotonic() + 5
    while not (runs / RUN / 'error.json').exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'timeout'


def test_the_watchdog_is_a_single_thread(runs):
    api._ensure_auto_watchdog()
    first = api._AUTO_WATCHDOG['thread']
    api._ensure_auto_watchdog()
    assert api._AUTO_WATCHDOG['thread'] is first and first.is_alive()


def test_enforcement_never_spawns_a_worker(runs, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('timeout enforcement must never start a new worker or retrain')
    register(sleeper(), api.AUTO_TIMEOUT_SECONDS + 5)
    monkeypatch.setattr(api.subprocess, 'Popen', refuse)
    assert api._enforce_auto_timeout(RUN) == 'killed'
