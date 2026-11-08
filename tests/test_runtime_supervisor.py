"""Operational supervisor (rladpath.runtime): identity-checked events, tree memory guard, bounded tree stop.

Small test programs only (no RL). Limits are passed per call; production limits are not touched. Every command carries a
unique tag so the autouse fixture can prove no tagged process survives a test. Run under a Windows venv, sys.executable is
the venv launcher, so the launcher/child split is exercised for real; under a base interpreter it is not, and the
child-allocation and orphan-child cases build an explicit parent/child tree instead.
"""
import json
import os
import sys
import threading
import time
import uuid

import psutil
import pytest

from rladpath.runtime import supervisor as sup
from rladpath.runtime.process_tree import JobTree

LIMIT = 500_000_000


@pytest.fixture
def tag():
    value = f'a1w-{uuid.uuid4().hex}'
    yield value
    deadline = time.time() + 10
    while time.time() < deadline:
        left = [p for p in psutil.process_iter(['cmdline']) if value in ' '.join(p.info['cmdline'] or [])]
        if not left:
            return
        time.sleep(.1)
    pytest.fail(f'orphan processes left: {[p.pid for p in left]}')


def cmd(code, tag):
    return [sys.executable, '-u', '-X', 'faulthandler', '-c', f'# {tag}\n{code}', tag]


def run(code, tmp_path, tag, name='attempt', **kw):
    kw.setdefault('timeout_seconds', 20)
    kw.setdefault('memory_limit_bytes', LIMIT)
    kw.setdefault('poll_interval', .02)
    kw.setdefault('stop_grace_seconds', 3)
    return sup.run_supervised(cmd(code, tag), tmp_path / name, **kw)


def _exit_record(tmp_path, name='attempt'):
    return json.loads((tmp_path / name / 'process_exit.json').read_text(encoding='utf-8'))


# ---------- the six historically failing situations (venv: launcher PID != executing PID) ----------
def test_completed_requires_accepted_identity_event(tmp_path, tag):
    r = run("print('done')", tmp_path, tag)
    assert r['termination_source'] == 'completed' and r['exit_code'] == 0
    assert r['termination_basis'] == 'terminal_event+exit_code'
    assert r['terminal_event']['event'] == 'completed' and r['terminal_event_rejected'] is None
    assert r['process_identity']['executing_pid_from_event'] == r['terminal_event']['pid']
    assert _exit_record(tmp_path) == json.loads(json.dumps(r, default=str))


def test_nonzero_exit_recorded_without_claiming_external_stop(tmp_path, tag):
    r = run('import sys; sys.exit(7)', tmp_path, tag)
    assert r['termination_source'] == 'nonzero_exit' and r['exit_code'] == 7
    assert r['terminal_event']['event'] == 'system_exit' and r['guard_action'] is None
    assert not (tmp_path / 'attempt/termination_marker.json').exists()


def test_python_exception_and_traceback_preserved(tmp_path, tag):
    r = run("import sys; print('before'); print('diagnostic', file=sys.stderr); raise ValueError('golden failure')", tmp_path, tag)
    assert r['termination_source'] == 'python_exception' and r['exit_code'] != 0
    assert 'before' in (tmp_path / 'attempt/stdout.log').read_text()
    err = (tmp_path / 'attempt/stderr.log').read_text()
    assert 'diagnostic' in err and 'Traceback' in err and 'ValueError: golden failure' in err


def test_failed_attempt_is_never_completed(tmp_path, tag):
    r = run('import sys; sys.exit(9)', tmp_path, tag)
    assert r['termination_source'] == 'nonzero_exit' and r['termination_source'] != 'completed'
    assert not (tmp_path / 'attempt/job.sha256').exists()


def test_retry_keeps_every_failed_attempt(tmp_path, tag):
    """Equivalent of the historical orchestrator test: each failed attempt keeps its own evidence; dirs are never reused."""
    for name in ('a1', 'a2'):
        r = run("raise ValueError('orchestrator evidence')", tmp_path, tag, name=name)
        assert r['termination_source'] == 'python_exception'
        assert 'ValueError: orchestrator evidence' in (tmp_path / name / 'stderr.log').read_text()
        assert _exit_record(tmp_path, name)['termination_source'] == 'python_exception'
    with pytest.raises(FileExistsError):
        run('pass', tmp_path, tag, name='a1')


def test_memory_guard_sees_child_and_stops_the_tree(tmp_path, tag):
    """Parent holds ~nothing; a child allocates 120 MB. The guard (60 MB, test-only limit) must fire and stop both."""
    code = ('import subprocess, sys, time\n'
            f'c = subprocess.Popen([sys.executable, "-c", "import time; b = bytearray(120_000_000); time.sleep(60)", "{tag}"])\n'
            'print(c.pid, flush=True)\n'
            'time.sleep(60)')
    r = run(code, tmp_path, tag, memory_limit_bytes=60_000_000, poll_interval=.05)
    assert r['termination_source'] == 'memory_guard' and r['termination_basis'] == 'guard_action'
    assert r['guard_action']['actor'] == 'supervisor_tree_memory_guard'
    assert r['peak_rss_bytes'] >= 60_000_000
    child = int((tmp_path / 'attempt/stdout.log').read_text().split()[0])
    assert child in r['tree_stop']['requested'] and r['tree_stop']['survivors'] == []
    assert not psutil.pid_exists(child) or psutil.Process(child).status() == psutil.STATUS_ZOMBIE
    marker = json.loads((tmp_path / 'attempt/termination_marker.json').read_text())
    assert marker['reason'] == 'memory_guard' and marker['memory_limit_bytes'] == 60_000_000


# ---------- other required situations ----------
def test_timeout_stops_tree_with_bounded_wait(tmp_path, tag):
    r = run("import time; print('alive', flush=True); time.sleep(60)", tmp_path, tag, timeout_seconds=.5, heartbeat_interval=.05)
    assert r['termination_source'] == 'timeout' and r['tree_stop']['survivors'] == []
    assert r['elapsed_seconds'] < 15
    assert (tmp_path / 'attempt/heartbeat.jsonl').stat().st_size > 0
    beat = json.loads((tmp_path / 'attempt/heartbeat.jsonl').read_text().splitlines()[0])
    assert beat['spawned_pid'] == r['pid'] and r['pid'] in beat['job_pids'] and 'peak_tree_bytes' in beat


def test_cancel_event_stops_tree(tmp_path, tag):
    cancel = threading.Event()
    threading.Timer(.6, cancel.set).start()
    r = run('import time; time.sleep(60)', tmp_path, tag, cancel_event=cancel)
    assert r['termination_source'] == 'external_termination'
    assert r['guard_action']['actor'] == 'orchestrator_cancel_event' and r['tree_stop']['survivors'] == []


def test_termination_request_file_is_attributed(tmp_path, tag):
    request = tmp_path / 'stop.request'
    threading.Timer(.6, lambda: request.write_text(json.dumps({'reason': 'external_termination', 'actor': 'test_requester'}))).start()
    r = run('import time; time.sleep(60)', tmp_path, tag, termination_request=request)
    assert r['termination_source'] == 'external_termination' and r['guard_action']['actor'] == 'test_requester'


def test_fast_exit_is_classified(tmp_path, tag):
    r = run('pass', tmp_path, tag)
    assert r['termination_source'] == 'completed' and r['exit_code'] == 0


def test_child_alive_after_parent_exit_is_stopped(tmp_path, tag):
    code = ('import subprocess, sys, time\n'
            f'c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "{tag}"])\n'
            'print(c.pid, flush=True)\n'
            'time.sleep(.6)')
    r = run(code, tmp_path, tag)
    child = int((tmp_path / 'attempt/stdout.log').read_text().split()[0])
    assert r['termination_source'] == 'completed'  # the job's own process finished normally
    assert child in r['leftover_stop']['requested'] and r['leftover_stop']['survivors'] == []
    assert not psutil.pid_exists(child) or psutil.Process(child).status() == psutil.STATUS_ZOMBIE


def test_zero_exit_without_event_is_unknown(tmp_path, tag):
    r = run('import os; os._exit(0)', tmp_path, tag)
    assert r['termination_source'] == 'unknown' and r['termination_basis'] == 'exit_code_only'
    assert r['terminal_event'] is None


def test_forged_event_from_inside_the_job_without_token_is_rejected(tmp_path, tag):
    """The worker writes an event with a wrong token, then exits without the wrapper's own event (os._exit)."""
    code = ('import json, os\n'
            "p = os.environ['RLADPATH_JOB_TERMINAL_EVENT']\n"
            "json.dump({'event': 'completed', 'code': 0, 'pid': os.getpid(), 'token': 'forged'}, open(p, 'w'))\n"
            'os._exit(0)')
    r = run(code, tmp_path, tag)
    assert r['terminal_event'] is None and r['terminal_event_rejected'] == 'token_mismatch'
    assert r['termination_source'] == 'unknown'


def test_event_from_process_outside_the_job_is_rejected(tag):
    me = psutil.Process()
    holder = psutil.Popen([sys.executable, '-c', 'import time; time.sleep(30)', tag])
    try:
        tree = JobTree(holder.pid)
        foreign = {'event': 'completed', 'code': 0, 'token': 't', 'pid': me.pid, 'ppid': me.ppid(), 'create_time': me.create_time()}
        assert sup.accept_terminal_event(foreign, 't', tree) == (None, 'process_not_in_job')
        reused = {**foreign, 'pid': holder.pid, 'create_time': tree.root_create_time - 100}  # same PID, other process
        assert sup.accept_terminal_event(reused, 't', tree) == (None, 'process_not_in_job')
        own = {**foreign, 'pid': holder.pid, 'ppid': me.pid, 'create_time': tree.root_create_time}
        assert sup.accept_terminal_event(own, 't', tree) == (own, None)
        assert sup.accept_terminal_event({**own, 'token': 'x'}, 't', tree) == (None, 'token_mismatch')
    finally:
        holder.kill()
        holder.wait(10)


def test_unreadable_member_makes_sample_incomplete_not_zero(tag):
    holder = psutil.Popen([sys.executable, '-c', 'import time; time.sleep(30)', tag])
    try:
        tree = JobTree(holder.pid)
        class Denied:
            pid = holder.pid
            def is_running(self): return True
            def create_time(self): return tree.root_create_time
            def memory_info(self): raise psutil.AccessDenied(holder.pid)
            def children(self, recursive=False): return []
        tree._members[holder.pid] = (tree.root_create_time, Denied())
        s = tree.sample()
        assert s['complete'] is False and s['processes_unmeasured'] == 1 and s['processes_measured'] == 0
    finally:
        holder.kill()
        holder.wait(10)
