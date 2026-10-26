"""Lock ownership and worker lifecycle for the auto analysis workflow.

These tests never mock the admission helper under test: only `subprocess.Popen` is replaced by a fake process,
so the real busy-check / reserve / spawn / register path (and its locking) is exercised. Every endpoint call runs
on a worker thread with a timeout, so a nested-lock hang fails as a hang instead of blocking the suite forever.
"""
import json
import threading

import pytest

from rladpath.api import service as api

DATASET = 'A3_REAL_V2_ACL_ABUSE'
CALL_TIMEOUT = 20.0


class FakeProcess:
    """Minimal stand-in for Popen: alive until `finish()`."""

    def __init__(self, returncode=None):
        self._returncode = returncode
        self.killed = False

    def poll(self):
        return self._returncode

    def wait(self, timeout=None):
        return self._returncode if self._returncode is not None else 0

    def kill(self):
        self.killed = True
        self._returncode = -9

    def finish(self, returncode=0):
        self._returncode = returncode


def call(function, *args, **kwargs):
    """Run an endpoint on a thread so a deadlock surfaces as a timeout, not a frozen test session."""
    box = {}

    def target():
        try:
            box['value'] = function(*args, **kwargs)
        except BaseException as error:  # noqa: BLE001 - re-raised on the calling thread below
            box['error'] = error
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(CALL_TIMEOUT)
    if thread.is_alive():
        pytest.fail(f'{getattr(function, "__name__", function)} did not return within {CALL_TIMEOUT}s '
                    '(nested lock / deadlock)')
    if 'error' in box:
        raise box['error']
    return box['value']


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'analysis_runs')
    for name in ('AUTO_PROCS', 'UNIFIED_PROCS', 'V22_PROCS', 'V2_PROCS'):
        monkeypatch.setattr(api, name, {})
    return tmp_path / 'analysis_runs'


@pytest.fixture
def spawned(monkeypatch):
    """Capture every Popen the service attempts, without ever starting a real worker."""
    created = []

    def fake_popen(command, **kwargs):
        process = FakeProcess()
        created.append({'command': command, 'process': process, 'kwargs': kwargs})
        return process
    monkeypatch.setattr(api.subprocess, 'Popen', fake_popen)
    return created


def start_dataset_run():
    return call(api.auto_analysis_dataset, api.AutoDatasetAnalysisRequest(datasetId=DATASET))


# ------------------------------------------------------------------------------------------------ deadlock


def test_auto_analysis_for_a_registered_dataset_returns_promptly(runs, spawned):
    row = start_dataset_run()
    assert row['runId'] and row['status'] == 'running'
    assert row['datasetId'] == DATASET
    assert len(spawned) == 1, 'exactly one worker must be spawned'
    assert 'rladpath.experiment_v2.auto_analysis' in spawned[0]['command']


def test_the_worker_process_is_registered_exactly_once(runs, spawned):
    row = start_dataset_run()
    assert list(api.AUTO_PROCS) == [row['runId']]
    assert api.AUTO_PROCS[row['runId']][0] is spawned[0]['process']


def test_a_second_request_while_a_worker_runs_is_refused_with_429(runs, spawned):
    first = start_dataset_run()
    with pytest.raises(api.HTTPException) as refused:
        start_dataset_run()
    assert refused.value.status_code == 429
    assert len(spawned) == 1, 'a refused request must not spawn a second worker'
    assert list(api.AUTO_PROCS) == [first['runId']]


def test_a_finished_worker_frees_the_slot_for_the_next_request(runs, spawned):
    first = start_dataset_run()
    api.AUTO_PROCS[first['runId']][0].finish(0)
    second = start_dataset_run()
    assert second['runId'] != first['runId']
    assert len(spawned) == 2


def test_concurrent_requests_admit_exactly_one_run(runs, spawned):
    """Two threads racing the admission path: one 202, one 429, never two workers."""
    results, errors = [], []
    barrier = threading.Barrier(2)

    def attempt():
        barrier.wait()
        try:
            results.append(api.auto_analysis_dataset(api.AutoDatasetAnalysisRequest(datasetId=DATASET)))
        except api.HTTPException as error:
            errors.append(error)

    threads = [threading.Thread(target=attempt, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(CALL_TIMEOUT)
        assert not thread.is_alive(), 'concurrent admission deadlocked'
    assert len(results) == 1 and len(errors) == 1, f'expected one accept and one refusal, got {results}/{errors}'
    assert errors[0].status_code == 429
    assert len(spawned) == 1
    assert len(api.AUTO_PROCS) == 1


# ------------------------------------------------------------------------------------------------ spawn failure


def test_a_spawn_failure_persists_an_error_and_leaves_no_running_run(runs, monkeypatch):
    def exploding_popen(command, **kwargs):
        raise OSError('simulated spawn failure')
    monkeypatch.setattr(api.subprocess, 'Popen', exploding_popen)

    with pytest.raises(api.HTTPException) as failed:
        start_dataset_run()
    assert failed.value.status_code >= 500
    assert api.AUTO_PROCS == {}, 'a failed spawn must not leave a reservation behind'
    directories = [d for d in runs.iterdir() if d.is_dir()] if runs.exists() else []
    assert directories, 'the attempted run must still be recorded'
    error = json.loads((directories[0] / 'error.json').read_text(encoding='utf-8'))
    assert error['code'] and error['message']
    row = api._auto_row(directories[0])
    assert row['status'] == 'failed', 'a run whose worker never started must never read as running'


def test_a_worker_that_exits_without_a_result_is_persisted_as_crashed(runs, spawned):
    row = start_dataset_run()
    directory = runs / row['runId']
    api.AUTO_PROCS[row['runId']][0].finish(1)
    observed = api._auto_row(directory)
    assert observed['status'] == 'failed'
    assert observed['error']['code'] == 'worker_crashed'
    persisted = json.loads((directory / 'error.json').read_text(encoding='utf-8'))
    assert persisted['code'] == 'worker_crashed', 'the crash verdict must survive an API restart'


def test_a_run_with_no_worker_after_an_api_restart_is_persisted_as_interrupted(runs, spawned, monkeypatch):
    row = start_dataset_run()
    directory = runs / row['runId']
    api.AUTO_PROCS.clear()  # the API restarted: the process table is empty but the run directory remains
    # Past the deadline immediately: _auto_row allows AUTO_TIMEOUT_SECONDS + 15 seconds of grace.
    monkeypatch.setattr(api, 'AUTO_TIMEOUT_SECONDS', -3600)
    observed = api._auto_row(directory)
    assert observed['status'] == 'interrupted'
    persisted = json.loads((directory / 'error.json').read_text(encoding='utf-8'))
    assert persisted['code'] == 'interrupted'


# ------------------------------------------------------------------------------------------------ retry


def test_retry_creates_a_child_run_and_keeps_the_parent(runs, spawned):
    parent = start_dataset_run()
    api.AUTO_PROCS[parent['runId']][0].finish(0)
    (runs / parent['runId'] / 'result.json').write_text(json.dumps({'analysis_level': 'unreachable'}), encoding='utf-8')

    child = call(api.auto_analysis_retry, parent['runId'])
    assert child['runId'] != parent['runId']
    assert child['parentRunId'] == parent['runId']
    assert len(spawned) == 2
    assert api._auto_row(runs / parent['runId'])['status'] == 'completed', 'the parent must be untouched'


def test_retry_is_refused_while_another_run_is_active(runs, spawned):
    parent = start_dataset_run()
    with pytest.raises(api.HTTPException) as refused:
        call(api.auto_analysis_retry, parent['runId'])
    assert refused.value.status_code == 429
    assert len(spawned) == 1


def test_a_running_run_cannot_be_hidden_from_history(runs, spawned):
    row = start_dataset_run()
    with pytest.raises(api.HTTPException) as refused:
        call(api.hide_unified_history, row['runId'])
    assert refused.value.status_code == 409
    assert not (runs / row['runId'] / 'history_tombstone.json').exists()
