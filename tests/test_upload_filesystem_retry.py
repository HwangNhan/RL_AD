"""Upload robustness at the service layer (src/rladpath/api/service.py).

The staging -> snapshot rename itself lives in snapshot_importer.py / intake.py, which protected configs
fingerprint, so it is not changed. What the service owns, and what these tests pin down:
  * only Windows access/sharing errors are retried, within a short monotonic budget;
  * every other failure fails immediately;
  * a filesystem failure is reported as such (503 + structured body), never as an invalid ZIP;
  * invalid ZIP stays 422, duplicate stays 409 with the existing dataset id;
  * nothing is published to the registry on failure;
  * every attempt is written to a structured diagnostic log without ZIP contents.
"""
import json
import socket
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from threading import Thread

import pytest
import uvicorn

from rladpath.api import intake
from rladpath.api import service as api


def windows_error(winerror, message='Access is denied'):
    error = PermissionError(None, message, 'C:/x/.staging-UP_x/.snapshot-staging-y', winerror)
    if getattr(error, 'winerror', None) != winerror:  # non-Windows interpreters ignore the 4th argument
        error.winerror = winerror
    return error


@contextmanager
def live_client():
    sock = socket.socket(); sock.bind(('127.0.0.1', 0))
    server = uvicorn.Server(uvicorn.Config(api.app, log_level='error', interface='asgi3', ws='none'))
    worker = Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(.01)
        assert server.started
        yield sock.getsockname()[1]
    finally:
        server.should_exit = True; worker.join(timeout=10); sock.close()


def post_zip(port, body=b'PK\x05\x06' + b'\0' * 18, name='demo.zip'):
    connection = HTTPConnection('127.0.0.1', port, timeout=60)
    connection.request('POST', '/api/datasets/upload', body=body,
                       headers={'Content-Type': 'application/zip', 'X-Upload-Filename': name})
    response = connection.getresponse()
    text = response.read().decode()
    connection.close()
    return response.status, text


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'UPLOADS_DIR', tmp_path / 'uploads')
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', tmp_path / 'registry')
    monkeypatch.setattr(api, 'INTAKE_DIAGNOSTICS', tmp_path / 'diagnostics' / 'intake_attempts.jsonl')
    monkeypatch.setattr(api, 'INTAKE_RETRY_BACKOFF', (0.001, 0.002, 0.004, 0.008))
    monkeypatch.setattr(api, 'INTAKE_MAX_ATTEMPTS', 5)
    (tmp_path / 'registry').mkdir()
    api.clear_dataset_cache()
    return tmp_path


def scripted_admit(monkeypatch, outcomes, summary=None):
    """Replace admit with a script of outcomes: an exception instance is raised, a string is returned."""
    calls = []

    def fake(source, *, root, uploads, registry, started):
        calls.append(source.name)
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome
    monkeypatch.setattr(api, 'admit', fake)
    monkeypatch.setattr(api, 'get_dataset_summary', lambda identity: summary or {'id': identity})
    return calls


def log_rows(isolated):
    path = isolated / 'diagnostics' / 'intake_attempts.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.is_file() else []


def test_a_transient_access_error_is_retried_and_then_succeeds(isolated, monkeypatch):
    calls = scripted_admit(monkeypatch, [windows_error(5), 'UP_ok'])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 201 and json.loads(text)['id'] == 'UP_ok'
    assert len(calls) == 2
    rows = log_rows(isolated)
    assert [r['ok'] for r in rows] == [False, True]
    assert rows[0]['winerror'] == 5 and rows[0]['retryable'] is True


@pytest.mark.parametrize('failures', [2, 3])
def test_multiple_transient_commit_errors_still_reach_a_later_success(isolated, monkeypatch, failures):
    calls = scripted_admit(monkeypatch, [windows_error(5)] * failures + ['UP_ok'])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 201 and json.loads(text)['id'] == 'UP_ok'
    assert len(calls) == failures + 1


def test_a_slow_first_attempt_does_not_consume_the_retry_backoff_budget(isolated, monkeypatch):
    """The inner atomic commit has its own bounded retries; that elapsed time must not suppress attempt two."""
    ticks = iter((0.0, 0.0, 2.9, 2.9, 2.9, 3.0, 3.0, 3.0))
    monkeypatch.setattr(api, 'perf_counter', lambda: next(ticks, 3.0))
    calls = scripted_admit(monkeypatch, [windows_error(5), 'UP_ok'])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 201 and json.loads(text)['id'] == 'UP_ok'
    assert len(calls) == 2


def test_a_persistent_access_error_stops_within_budget_and_is_reported_as_filesystem(isolated, monkeypatch):
    calls = scripted_admit(monkeypatch, [windows_error(5)])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 503, 'a filesystem failure is not an invalid ZIP'
    detail = json.loads(text)['detail']
    assert detail['code'] == 'filesystem_error' and detail['winerror'] == 5
    assert detail['attempts'] == len(calls) == api.INTAKE_MAX_ATTEMPTS
    assert detail['retryable'] is True
    assert not list((isolated / 'registry').glob('*')), 'nothing may be published on failure'


def test_sharing_and_lock_violations_are_retried_too(isolated, monkeypatch):
    for code in (32, 33):
        calls = scripted_admit(monkeypatch, [windows_error(code, 'in use'), 'UP_ok'])
        with live_client() as port:
            status, _ = post_zip(port)
        assert status == 201 and len(calls) == 2


def test_other_os_errors_fail_immediately(isolated, monkeypatch):
    calls = scripted_admit(monkeypatch, [FileNotFoundError(2, 'No such file')])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 503 and len(calls) == 1
    detail = json.loads(text)['detail']
    assert detail['code'] == 'filesystem_error' and detail['retryable'] is False


def test_an_invalid_zip_fails_immediately_as_422_without_retry(isolated, monkeypatch):
    calls = scripted_admit(monkeypatch, [ValueError('Invalid/unsupported ZIP: bad header')])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 422 and len(calls) == 1
    assert 'Invalid/unsupported ZIP' in text


def test_a_duplicate_keeps_the_409_contract_with_the_existing_id(isolated, monkeypatch):
    calls = scripted_admit(monkeypatch, [intake.DuplicateUpload('UP_existing')])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 409 and len(calls) == 1
    assert json.loads(text)['detail']['datasetId'] == 'UP_existing'


def test_the_original_error_survives_a_failing_cleanup(isolated, monkeypatch):
    """admit's cleanup raising inside `finally` chains the rename error as __context__: both must be reported."""
    original = windows_error(5)
    try:
        try:
            raise original
        finally:
            raise OSError(39, 'Directory not empty during cleanup')
    except OSError as cleanup:
        chained = cleanup
    scripted_admit(monkeypatch, [chained])
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 503
    detail = json.loads(text)['detail']
    assert any('Access is denied' in item for item in detail['chain']), 'the original rename error was lost'
    assert 'Directory not empty' in detail['message']


def test_the_diagnostic_log_never_contains_zip_bytes(isolated, monkeypatch):
    scripted_admit(monkeypatch, [windows_error(5)])
    secret = b'PK\x03\x04' + b'SECRET-PAYLOAD-' * 20
    with live_client() as port:
        post_zip(port, body=secret)
    text = (isolated / 'diagnostics' / 'intake_attempts.jsonl').read_text(encoding='utf-8')
    assert 'SECRET-PAYLOAD' not in text
    for row in log_rows(isolated):
        assert {'operation', 'attempt', 'elapsed_seconds', 'ok', 'errno', 'winerror', 'paths', 'retryable',
                'leftover_staging'} <= set(row)


def test_retry_waits_stay_within_the_budget():
    assert api.INTAKE_MAX_ATTEMPTS == 5
    assert sum(api.INTAKE_RETRY_BACKOFF) <= 2.0
    assert api.INTAKE_MAX_ATTEMPTS == len(api.INTAKE_RETRY_BACKOFF) + 1


def lock_incoming_cleanup(monkeypatch):
    """Make removing the request's own .incoming-* folder fail; every other rmtree behaves normally."""
    original = api.shutil.rmtree

    def refuse_incoming(path, *args, **kwargs):
        if '.incoming-' in str(path):
            raise windows_error(32, 'The process cannot access the file because it is being used')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(api.shutil, 'rmtree', refuse_incoming)


def test_a_cleanup_failure_after_commit_keeps_the_upload_successful(isolated, monkeypatch):
    scripted_admit(monkeypatch, ['UP_committed'])
    lock_incoming_cleanup(monkeypatch)
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 201 and json.loads(text)['id'] == 'UP_committed', 'a committed dataset must not turn into a failure'
    cleanup = [r for r in log_rows(isolated) if r['operation'] == 'cleanup_incoming']
    assert cleanup and cleanup[0]['ok'] is False and cleanup[0]['winerror'] == 32
    assert cleanup[0]['still_exists'] is True and '.incoming-' in cleanup[0]['paths'][0]


def test_a_cleanup_failure_never_replaces_the_primary_error(isolated, monkeypatch):
    for primary, expected in ((ValueError('Invalid/unsupported ZIP: bad header'), 422),
                              (windows_error(5), 503)):
        scripted_admit(monkeypatch, [primary])
        lock_incoming_cleanup(monkeypatch)
        with live_client() as port:
            status, text = post_zip(port)
        assert status == expected, f'cleanup error replaced the primary {type(primary).__name__}'
        assert '.incoming-' not in text or 'being used' not in text
    assert any(r['operation'] == 'cleanup_incoming' for r in log_rows(isolated))


def test_a_filesystem_error_outside_admit_is_503_not_invalid_zip(isolated, monkeypatch):
    def broken_mkdtemp(*args, **kwargs):
        raise windows_error(5)
    monkeypatch.setattr(api.tempfile, 'mkdtemp', broken_mkdtemp)
    with live_client() as port:
        status, text = post_zip(port)
    assert status == 503 and json.loads(text)['detail']['code'] == 'filesystem_error'
