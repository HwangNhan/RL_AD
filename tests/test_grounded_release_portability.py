"""grounded_release_hardening_v1: the worker's file retry and the process identity behave the same on Windows and POSIX.

Windows errors are simulated with an explicit `winerror` attribute. On POSIX `OSError(None, msg, None, 5)` has no winerror and
is not a PermissionError, so the simulation must not depend on the interpreter turning it into one.
"""
from __future__ import annotations

import errno
import io
import json
import subprocess
import sys
import time

import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.api import process_identity as pi
from rladpath.experiment_v2 import grounded_analysis_v1 as ga


class WindowsSharingError(OSError):
    """What the Windows branch has to recognise, whatever platform the test runs on."""

    def __init__(self, code):
        super().__init__(errno.EIO, 'simulated Windows error')
        self._code = code

    @property
    def winerror(self):
        return self._code


@pytest.fixture
def no_sleep(monkeypatch):
    naps = []
    monkeypatch.setattr(ga.time, 'sleep', naps.append)
    return naps


def replace_failing(monkeypatch, error, failures=None):
    real, calls = ga.os.replace, []

    def replace(src, dst):
        calls.append(dst)
        if failures is None or len(calls) <= failures:
            raise error
        return real(src, dst)
    monkeypatch.setattr(ga.os, 'replace', replace)
    return calls


# ---- bounded retry ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('code', sorted(ga.REPLACE_RETRY_WINERRORS))
def test_sharing_violations_are_retried_and_then_succeed(tmp_path, monkeypatch, no_sleep, code):
    calls = replace_failing(monkeypatch, WindowsSharingError(code), failures=2)
    ga._atomic(tmp_path / 'p.json', {'phase': 'x'})
    assert len(calls) == 3 and len(no_sleep) == 2
    assert json.loads((tmp_path / 'p.json').read_text(encoding='utf-8')) == {'phase': 'x'}


def test_retry_is_bounded_and_the_error_is_raised(tmp_path, monkeypatch, no_sleep):
    calls = replace_failing(monkeypatch, WindowsSharingError(32))
    with pytest.raises(OSError) as caught:
        ga._atomic(tmp_path / 'p.json', {'phase': 'x'}, attempts=5)
    assert caught.value.winerror == 32 and len(calls) == 5 and len(no_sleep) == 4


def test_giving_up_leaves_no_temporary_file(tmp_path, monkeypatch, no_sleep):
    replace_failing(monkeypatch, WindowsSharingError(32))
    with pytest.raises(OSError):
        ga._atomic(tmp_path / 'p.json', {'phase': 'x'}, attempts=2)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('error', [
    OSError(errno.ENOSPC, 'no space left'),
    OSError(errno.EIO, 'input/output error'),
    PermissionError(errno.EACCES, 'denied, and not a Windows sharing violation'),
    WindowsSharingError(2),   # a Windows code outside the sharing set
], ids=['no-space', 'io', 'posix-permission', 'other-winerror'])
def test_other_os_errors_are_not_retried(tmp_path, monkeypatch, no_sleep, error):
    calls = replace_failing(monkeypatch, error)
    with pytest.raises(OSError):
        ga._atomic(tmp_path / 'p.json', {'phase': 'x'})
    assert len(calls) == 1 and no_sleep == []


# ---- process identity --------------------------------------------------------------------------------------------------------------
def fake_stat(monkeypatch, content):
    monkeypatch.setattr('builtins.open', lambda path, *a, **k: io.StringIO(content), raising=True)


def stat_line(state, start=4242):
    # pid (comm) state ppid ... with starttime as the 22nd field overall; the comm may contain spaces and parentheses
    rest = ' '.join(['1'] * 18 + [str(start)] + ['0'] * 10)
    return f'123 (py (worker) x) {state} {rest}\n'


@pytest.mark.parametrize('state', ['R', 'S', 'D'])
def test_posix_token_of_a_running_process_is_its_start_tick(monkeypatch, state):
    fake_stat(monkeypatch, stat_line(state))
    assert pi._posix(123) == 4242


@pytest.mark.parametrize('state', ['Z', 'X', 'x'])
def test_posix_process_that_already_ended_has_no_token(monkeypatch, state):
    """An unreaped child keeps its /proc entry: reading only the start tick made a dead worker look alive."""
    fake_stat(monkeypatch, stat_line(state))
    assert pi._posix(123) is None


def test_invalid_pids_have_no_token():
    for pid in (None, 0, -1, '123', 1.5):
        assert pi.start_token(pid) is None


def test_wait_for_token_returns_at_once_for_a_live_process():
    assert pi.wait_for_token(__import__('os').getpid(), timeout=1.0) == pi.start_token(__import__('os').getpid())


def test_wait_for_token_is_bounded(monkeypatch):
    calls = []
    monkeypatch.setattr(pi, 'start_token', lambda pid: calls.append(pid))
    started = time.monotonic()
    assert pi.wait_for_token(123, timeout=0.05, interval=0.01) is None
    assert time.monotonic() - started < 5 and len(calls) >= 2


def test_wait_for_token_handles_a_process_that_becomes_inspectable_late(monkeypatch):
    answers = iter([None, None, 77])
    monkeypatch.setattr(pi, 'start_token', lambda pid: next(answers))
    assert pi.wait_for_token(123, timeout=5.0, interval=0.0) == 77


def test_real_child_has_a_stable_token_and_loses_it_when_it_ends():
    """A real process; every wait is bounded and the child is always cleaned up. It is deliberately not reaped before the
    identity check: an unreaped child is the POSIX case the check has to get right."""
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
    try:
        token = pi.wait_for_token(child.pid, timeout=30.0)
        assert token is not None and pi.start_token(child.pid) == token
        child.kill()
        deadline = time.monotonic() + 30.0
        while pi.start_token(child.pid) == token and time.monotonic() < deadline:
            time.sleep(0.02)
        assert pi.start_token(child.pid) != token
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=30)


# ---- orphan detection keeps working --------------------------------------------------------------------------------------------------
def run_dir(root, aid):
    d = root / aid
    d.mkdir(parents=True)
    (d / 'request.json').write_text(json.dumps({'analysisId': aid, 'startedAt': '2999-01-01T00:00:00+00:00'}), encoding='utf-8')
    return d


def test_recycled_pid_with_another_identity_is_not_our_worker(tmp_path, monkeypatch):
    """A live PID is not enough: this process exists, but it is not the worker that was recorded."""
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'PROCS', {})
    aid = 'a' * 32
    d = run_dir(tmp_path, aid)
    own = __import__('os').getpid()
    (d / 'worker.json').write_text(json.dumps({'pid': own, 'startToken': (pi.start_token(own) or 0) + 1}), encoding='utf-8')
    assert gapi.status(aid)['status'] == 'interrupted'


def test_worker_without_a_recorded_identity_is_not_trusted(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'PROCS', {})
    aid = 'b' * 32
    d = run_dir(tmp_path, aid)
    (d / 'worker.json').write_text(json.dumps({'pid': __import__('os').getpid(), 'startToken': None}), encoding='utf-8')
    assert gapi.status(aid)['status'] == 'interrupted'


# ---- a finished worker is reaped, not left for the next start or the garbage collector --------------------------------------------
class FinishedProc:
    pid = 999999

    def __init__(self, wait_error=None):
        self.returncode, self.waited, self.wait_error = None, [], wait_error

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.waited.append(timeout)
        if self.wait_error:
            raise self.wait_error
        self.returncode = 0
        return 0


@pytest.mark.parametrize('record', ['result.json', 'error.json'])
def test_status_of_a_finished_job_reaps_its_worker(tmp_path, monkeypatch, record):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    aid = 'c' * 32
    d = run_dir(tmp_path, aid)
    (d / record).write_text('{"code": "x", "message": "y"}', encoding='utf-8')
    proc = FinishedProc()
    monkeypatch.setattr(gapi, 'PROCS', {aid: (proc, gapi.perf_counter())})
    gapi.status(aid)
    assert proc.returncode == 0 and gapi.PROCS == {}
    assert proc.waited and all(t is not None and t > 0 for t in proc.waited), 'the wait must have a finite timeout'


def test_a_worker_slow_to_exit_does_not_block_the_status_and_stays_tracked(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    aid = 'd' * 32
    d = run_dir(tmp_path, aid)
    (d / 'result.json').write_text('{}', encoding='utf-8')
    proc = FinishedProc(subprocess.TimeoutExpired('worker', 1))
    monkeypatch.setattr(gapi, 'PROCS', {aid: (proc, gapi.perf_counter())})
    assert gapi.status(aid)['status'] == 'completed'
    assert aid in gapi.PROCS, 'still running: it must stay visible so that it can be reaped later'


def test_a_real_finished_worker_leaves_no_unwaited_popen(tmp_path, monkeypatch):
    """A real child, bounded waits, always cleaned up."""
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    aid = 'e' * 32
    d = run_dir(tmp_path, aid)
    child = subprocess.Popen([sys.executable, '-c', 'pass'])
    try:
        monkeypatch.setattr(gapi, 'PROCS', {aid: (child, gapi.perf_counter())})
        (d / 'result.json').write_text('{}', encoding='utf-8')
        assert child.returncode is None
        assert gapi.status(aid)['status'] == 'completed'
        assert child.returncode is not None and gapi.PROCS == {}
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=30)
