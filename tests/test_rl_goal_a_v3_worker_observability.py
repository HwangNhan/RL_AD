"""Worker failures retain their evidence and never create a completed row."""
from pathlib import Path
import sys
import threading
import time

import psutil
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from rl_goal_a_v3_worker import run_observed  # noqa: E402
import rl_goal_a_v3_runner as runner  # noqa: E402


def command(code):
    return [sys.executable, '-u', '-X', 'faulthandler', '-c', code]


def test_python_exception_and_traceback_preserved(tmp_path):
    result = run_observed(command("import sys; print('before'); print('diagnostic',file=sys.stderr); raise ValueError('golden failure')"),
                          tmp_path / 'attempt', timeout_seconds=5, memory_limit_bytes=500_000_000, poll_interval=.02)
    assert result['termination_source'] == 'python_exception'
    assert result['exit_code'] != 0
    assert 'before' in (tmp_path / 'attempt/stdout.log').read_text()
    stderr = (tmp_path / 'attempt/stderr.log').read_text()
    assert 'diagnostic' in stderr and 'Traceback' in stderr and 'ValueError: golden failure' in stderr
    assert not runner.valid_row(tmp_path / 'attempt/job.json')
    assert (tmp_path / 'attempt/process_exit.json').is_file()


def test_nonzero_exit_is_recorded(tmp_path):
    result = run_observed(command('import sys; sys.exit(7)'), tmp_path / 'attempt',
                          timeout_seconds=5, memory_limit_bytes=500_000_000, poll_interval=.02)
    assert result['termination_source'] == 'nonzero_exit'
    assert result['exit_code'] == 7
    assert result['terminal_event']['event'] == 'system_exit'
    assert not runner.valid_row(tmp_path / 'attempt/job.json')


def test_timeout_records_cause_and_heartbeat(tmp_path):
    result = run_observed(command("import time; print('alive',flush=True); time.sleep(10)"), tmp_path / 'attempt',
                          timeout_seconds=.4, memory_limit_bytes=500_000_000, poll_interval=.02, heartbeat_interval=.05)
    assert result['termination_source'] == 'timeout'
    assert result['exit_code'] is not None
    assert (tmp_path / 'attempt/heartbeat.jsonl').stat().st_size > 0
    import json
    marker = json.loads((tmp_path / 'attempt/termination_marker.json').read_text())
    assert marker['reason'] == 'timeout' and marker['actor'] == 'observed_worker_timeout_guard'
    assert not runner.valid_row(tmp_path / 'attempt/job.json')


def test_memory_guard_records_cause(tmp_path):
    result = run_observed(command('import time; x=bytearray(80_000_000); time.sleep(10)'), tmp_path / 'attempt',
                          timeout_seconds=5, memory_limit_bytes=35_000_000, poll_interval=.02)
    assert result['termination_source'] == 'memory_guard'
    assert result['peak_rss_bytes'] >= 35_000_000
    import json
    marker = json.loads((tmp_path / 'attempt/termination_marker.json').read_text())
    assert marker['reason'] == 'memory_guard' and marker['actor'] == 'observed_worker_memory_guard'
    assert not runner.valid_row(tmp_path / 'attempt/job.json')


def test_external_termination_is_not_misreported_as_timeout(tmp_path):
    attempt = tmp_path / 'attempt'
    request = tmp_path / 'terminate.request'
    def request_stop():
        for _ in range(200):
            if (attempt / 'heartbeat.jsonl').exists():
                import json
                request.write_text(json.dumps({'reason': 'external_termination', 'actor': 'test_requester'}), encoding='utf-8')
                return
            time.sleep(.01)
    thread = threading.Thread(target=request_stop)
    thread.start()
    result = run_observed(command('import time; time.sleep(10)'), attempt, timeout_seconds=5,
                          memory_limit_bytes=500_000_000, poll_interval=.02, heartbeat_interval=.02,
                          termination_request=request)
    thread.join()
    assert result['termination_source'] == 'external_termination'
    assert result['exit_code'] is not None
    import json
    assert json.loads((attempt / 'termination_marker.json').read_text())['actor'] == 'test_requester'
    assert not runner.valid_row(attempt / 'job.json')


def test_failed_attempt_does_not_cause_resume_skip(tmp_path):
    attempt = tmp_path / 'attempt'
    result = run_observed(command('import sys; sys.exit(9)'), attempt, timeout_seconds=5,
                          memory_limit_bytes=500_000_000, poll_interval=.02)
    assert result['termination_source'] == 'nonzero_exit'
    assert not runner.valid_row(attempt / 'job.json')
    assert not (attempt / 'job.sha256').exists()


def test_unattributed_external_termination_is_not_fabricated(tmp_path):
    attempt = tmp_path / 'attempt'
    def terminate_independently():
        for _ in range(200):
            heartbeat = attempt / 'heartbeat.jsonl'
            if heartbeat.exists() and heartbeat.stat().st_size:
                import json
                pid = json.loads(heartbeat.read_text().splitlines()[0])['pid']
                psutil.Process(pid).terminate()
                return
            time.sleep(.01)
    thread = threading.Thread(target=terminate_independently)
    thread.start()
    result = run_observed(command('import time; time.sleep(10)'), attempt, timeout_seconds=5,
                          memory_limit_bytes=500_000_000, poll_interval=.02, heartbeat_interval=.02)
    thread.join()
    assert result['termination_source'] == 'unknown'
    assert result['exit_code'] is not None


def test_normal_completion_requires_structured_event(tmp_path):
    result = run_observed(command("print('done')"), tmp_path / 'attempt', timeout_seconds=5,
                          memory_limit_bytes=500_000_000, poll_interval=.02)
    assert result['termination_source'] == 'completed'
    assert result['terminal_event']['event'] == 'completed'
    assert result['exit_code'] == 0


def test_zero_exit_without_terminal_event_is_unknown(tmp_path):
    result = run_observed(command('import os; os._exit(0)'), tmp_path / 'attempt', timeout_seconds=5,
                          memory_limit_bytes=500_000_000, poll_interval=.02)
    assert result['termination_source'] == 'unknown'
    assert result['exit_code'] == 0 and result['terminal_event'] is None


def test_orchestrator_preserves_failure_and_retries_job(tmp_path, monkeypatch):
    import json
    import rl_goal_a_v3_worker as worker
    runs = tmp_path / 'runs'
    planfile = tmp_path / 'plan.json'
    lockfile = tmp_path / 'runtime.json'
    planfile.write_text('{}', encoding='utf-8')
    lockfile.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(runner, 'RUNS', runs)
    monkeypatch.setattr(runner, 'LOCK', runs / 'runner.lock')
    monkeypatch.setattr(runner, 'PLAN', planfile)
    monkeypatch.setattr(runner, 'RUNTIME_LOCK', lockfile)
    plan = {'smoke_entries': ['1026'], 'smoke_manifest_seeds': [20261104], 'entries': [],
            'full_manifest_seeds': [], 'dataset_sha256': 'fixture', 'smoke_q_seed': 1, 'q_seeds': [101]}
    original = worker.run_observed
    calls = []
    def fake(_command, attempt, **kwargs):
        calls.append(attempt)
        return original(command("raise ValueError('orchestrator evidence')"), attempt,
                        timeout_seconds=5, memory_limit_bytes=500_000_000, poll_interval=.02,
                        on_start=kwargs.get('on_start'), on_finish=kwargs.get('on_finish'))
    monkeypatch.setattr(worker, 'run_observed', fake)
    for _ in range(2):
        with pytest.raises(RuntimeError, match='python_exception'):
            runner.orchestrate(plan, 'smoke', 1)
        assert not runner.valid_row(runner.row_path('smoke', 20261104, '1026'))
    assert len(calls) == 2
    for attempt in calls:
        assert 'ValueError: orchestrator evidence' in (attempt / 'stderr.log').read_text()
        assert json.loads((attempt / 'process_exit.json').read_text())['termination_source'] == 'python_exception'
