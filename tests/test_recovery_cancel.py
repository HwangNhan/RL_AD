"""GD4: durable cancel, recovery classification after an API restart, and explicit resume."""
import json
import subprocess
import sys
import time

import pytest
from fastapi import HTTPException

from rladpath.api import service as api
from rladpath.api import process_identity as ident
from rladpath.experiment_v2 import auto_analysis
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_retry_checkpoint import identity

RUN = 'd' * 32
NOW = time.time()


def sleeper():
    return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    (tmp_path / RUN).mkdir()
    api._write_manifest(tmp_path / RUN, {'run_id': RUN, 'dataset_id': 'UP_1', 'started_at': '2026-10-27T00:00:00+00:00',
                                         **api._depth_fields('deep')})
    yield tmp_path
    with api.V2_LOCK:
        entry = api.AUTO_PROCS.pop(RUN, None)
    if entry is not None and entry[0].poll() is None:
        entry[0].kill(); entry[0].wait(timeout=10)


@pytest.fixture
def spawned():
    started = []
    yield started
    for process in started:
        if process.poll() is None:
            process.kill(); process.wait(timeout=10)


def register(process, age_seconds=5):
    with api.V2_LOCK:
        api.AUTO_PROCS[RUN] = (process, time.perf_counter() - age_seconds)


def checkpoint(runs, *, deadline_in=5000.0, corrupt=False):
    path = runs / RUN / 'checkpoint.json'
    store = ck.CheckpointStore(path, identity(), now=lambda: time.time() - (14400.0 - deadline_in))
    store.begin(workflow_deadline_seconds=14400.0, selection_deadline_seconds=10800.0)
    if corrupt:
        path.write_bytes(path.read_bytes()[:30])
    return path


# ------------------------------------------------------------------------------------- durable cancel


def test_the_cancel_marker_stores_its_own_timestamp(runs, spawned):
    process = sleeper(); spawned.append(process); register(process)
    before = time.time()
    api._request_cancel(RUN)
    marker = json.loads((runs / RUN / 'cancel.requested').read_text(encoding='utf-8'))
    assert before <= marker['requested_at_epoch'] <= time.time() and marker['requested_at']


def test_cancel_is_idempotent_and_keeps_the_first_timestamp(runs, spawned):
    process = sleeper(); spawned.append(process); register(process)
    api._request_cancel(RUN)
    first = (runs / RUN / 'cancel.requested').read_text(encoding='utf-8')
    time.sleep(0.05)
    api._request_cancel(RUN)
    assert (runs / RUN / 'cancel.requested').read_text(encoding='utf-8') == first


def test_the_grace_period_survives_an_api_restart(runs, spawned):
    """No in-memory record: the marker says the request is 100 s old, so a fresh API process kills the worker."""
    process = sleeper(); spawned.append(process); register(process)
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - 100}), encoding='utf-8')
    assert not hasattr(api, '_CANCEL_SEEN')
    assert api._enforce_auto_cancel(RUN) == 'killed' and process.poll() is not None
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'cancelled'


def test_a_recent_request_is_inside_the_grace_period_even_after_a_restart(runs, spawned):
    process = sleeper(); spawned.append(process); register(process)
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - 5}), encoding='utf-8')
    assert api._enforce_auto_cancel(RUN) is None and process.poll() is None


def test_a_committed_result_wins_the_cancel_race(runs, spawned):
    process = sleeper(); spawned.append(process); register(process)
    (runs / RUN / 'result.json').write_text('{"analysis_level": "path_and_choke_point"}', encoding='utf-8')
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - 100}), encoding='utf-8')
    api._enforce_auto_cancel(RUN)
    assert not (runs / RUN / 'error.json').exists()
    assert json.loads((runs / RUN / 'result.json').read_text(encoding='utf-8'))['analysis_level'] == 'path_and_choke_point'


def test_a_killed_cancel_is_distinguishable_from_a_crash_and_from_a_timeout(runs, spawned):
    process = sleeper(); spawned.append(process); register(process)
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - 100}), encoding='utf-8')
    api._enforce_auto_cancel(RUN)
    row = api._auto_row(runs / RUN)
    assert row['error']['code'] == 'cancelled' and row['recovery']['classification'] == 'cancelled'


# ------------------------------------------------------------------------------------- classification


def classify(runs):
    return api.classify_run(runs / RUN)


def test_a_committed_result_is_completed(runs):
    (runs / RUN / 'result.json').write_text('{}', encoding='utf-8')
    assert classify(runs)['classification'] == 'completed'


def test_a_legacy_run_without_any_checkpoint_still_reads_as_completed_with_a_result(runs):
    (runs / RUN / 'result.json').write_text('{}', encoding='utf-8')
    row = api._auto_row(runs / RUN)
    assert row['status'] == 'completed' and 'recovery' in row


def test_a_cancelled_error_or_a_marker_alone_is_cancelled(runs):
    (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8')
    assert classify(runs)['classification'] == 'cancelled'
    (runs / RUN / 'cancel.requested').unlink()
    (runs / RUN / 'error.json').write_text(json.dumps({'code': 'cancelled'}), encoding='utf-8')
    assert classify(runs)['classification'] == 'cancelled'


def test_a_valid_checkpoint_with_time_left_is_resumable(runs):
    checkpoint(runs, deadline_in=5000)
    found = classify(runs)
    assert found['classification'] == 'resumable' and found['remaining_seconds'] > 4000


def test_an_expired_deadline_is_deadline_exhausted_not_resumable(runs):
    checkpoint(runs, deadline_in=-10)
    assert classify(runs)['classification'] == 'deadline_exhausted'


def test_a_corrupt_checkpoint_is_unrecoverable_with_its_reason(runs):
    checkpoint(runs, corrupt=True)
    found = classify(runs)
    assert found['classification'] == 'crashed_unrecoverable' and found['reason'] == 'checkpoint_unreadable'


def test_no_checkpoint_and_no_result_is_unrecoverable(runs):
    found = classify(runs)
    assert found['classification'] == 'crashed_unrecoverable' and found['reason'] == 'no_checkpoint'


def test_a_worker_error_naming_a_fingerprint_mismatch_is_classified_as_such(runs):
    checkpoint(runs)
    (runs / RUN / 'error.json').write_text(json.dumps({'code': 'fingerprint_mismatch', 'fields': ['graph_fingerprint']}),
                                           encoding='utf-8')
    assert classify(runs)['classification'] == 'fingerprint_mismatch'


def test_a_live_owned_worker_is_running_not_recovered(runs, spawned):
    process = sleeper(); spawned.append(process)
    api._write_worker_record(runs / RUN, process)
    found = classify(runs)
    assert found['classification'] == 'running_orphan' and process.poll() is None


# ------------------------------------------------------------------------------------- recovery sweep


def test_recovery_persists_terminal_classes_and_leaves_resumable_runs_alone(runs):
    checkpoint(runs, deadline_in=-10)
    api.recover_runs()
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'deadline_exhausted'
    assert json.loads((runs / RUN / 'recovery.json').read_text(encoding='utf-8'))['classification'] == 'deadline_exhausted'


def test_recovery_marks_a_cancel_marker_run_cancelled_and_never_restarts_it(runs):
    (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8')
    api.recover_runs()
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'cancelled'
    assert RUN not in api.AUTO_PROCS


def test_recovery_leaves_a_resumable_run_resumable_without_spawning_anything(runs, monkeypatch):
    checkpoint(runs, deadline_in=5000)
    monkeypatch.setattr(api.subprocess, 'Popen', lambda *a, **k: pytest.fail('recovery must never spawn a worker'))
    api.recover_runs()
    assert not (runs / RUN / 'error.json').exists()
    assert api._auto_row(runs / RUN)['status'] == 'resumable'


def test_recovery_never_overwrites_a_committed_result(runs):
    (runs / RUN / 'result.json').write_text('{}', encoding='utf-8')
    (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8')
    api.recover_runs()
    assert not (runs / RUN / 'error.json').exists()


def test_recovery_is_idempotent(runs):
    checkpoint(runs, deadline_in=-10)
    api.recover_runs()
    first = (runs / RUN / 'error.json').read_text(encoding='utf-8')
    api.recover_runs()
    assert (runs / RUN / 'error.json').read_text(encoding='utf-8') == first


def test_a_legacy_unrecoverable_run_keeps_the_old_interrupted_code(runs):
    api.recover_runs()
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'interrupted'


# ------------------------------------------------------------------------------------- process ownership


def test_the_process_identity_token_is_stable_and_none_for_a_dead_pid(spawned):
    process = sleeper(); spawned.append(process)
    assert ident.start_token(process.pid) == ident.start_token(process.pid) is not None
    assert ident.start_token(2 ** 22 + 12345) is None


def test_only_the_recorded_process_is_ever_killed(runs, spawned):
    mine, stranger = sleeper(), sleeper()
    spawned.extend([mine, stranger])
    api._write_worker_record(runs / RUN, mine)
    record = json.loads((runs / RUN / 'worker.json').read_text(encoding='utf-8'))
    # The pid was recycled by an unrelated process: same pid, different start token => not ours.
    (runs / RUN / 'worker.json').write_text(json.dumps({**record, 'pid': stranger.pid}), encoding='utf-8')
    assert api._kill_owned_worker(runs / RUN) is False and stranger.poll() is None
    (runs / RUN / 'worker.json').write_text(json.dumps(record), encoding='utf-8')
    assert api._kill_owned_worker(runs / RUN) is True
    mine.wait(timeout=10)
    assert mine.poll() is not None and stranger.poll() is None


def test_a_run_without_a_worker_record_never_kills_anything(runs):
    assert api._kill_owned_worker(runs / RUN) is False


def test_watchdog_does_not_touch_a_process_it_does_not_own(runs, spawned):
    stranger = sleeper(); spawned.append(stranger)
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - 1000}), encoding='utf-8')
    api._enforce_auto_cancel(RUN)
    assert stranger.poll() is None


# ------------------------------------------------------------------------------------- explicit resume


@pytest.fixture
def fake_popen(monkeypatch):
    calls = []

    class Alive:
        pid = 4242
        def poll(self): return None
    monkeypatch.setattr(api.subprocess, 'Popen', lambda command, **kw: calls.append(command) or Alive())
    monkeypatch.setattr(api, 'process_start_token', lambda pid: 1)
    yield calls
    with api.V2_LOCK:
        api.AUTO_PROCS.pop(RUN, None)


def test_resume_respawns_only_a_resumable_run_and_marks_the_request(runs, fake_popen):
    checkpoint(runs, deadline_in=5000)
    (runs / RUN / 'request.json').write_text(json.dumps({'datasetId': 'UP_1', 'analysisDepth': 'deep'}), encoding='utf-8')
    row = api.resume_auto_run(RUN)
    assert len(fake_popen) == 1 and row['status'] == 'running'
    assert json.loads((runs / RUN / 'request.json').read_text(encoding='utf-8'))['resume'] is True


@pytest.mark.parametrize('setup,code', [
    (lambda runs: (runs / RUN / 'result.json').write_text('{}', encoding='utf-8'), 409),
    (lambda runs: (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8'), 409),
    (lambda runs: checkpoint(runs, deadline_in=-10), 409),
    (lambda runs: None, 409),
])
def test_resume_is_refused_for_completed_cancelled_expired_and_unrecoverable_runs(runs, fake_popen, setup, code):
    setup(runs)
    with pytest.raises(HTTPException) as refusal:
        api.resume_auto_run(RUN)
    assert refusal.value.status_code == code and fake_popen == []


def test_a_cancelled_run_is_never_resumed_even_with_a_valid_checkpoint(runs, fake_popen):
    checkpoint(runs, deadline_in=5000)
    (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8')
    with pytest.raises(HTTPException):
        api.resume_auto_run(RUN)
    assert fake_popen == []


# ------------------------------------------------------------------------------------- worker side


def test_cooperative_cancel_raises_cancelled_at_a_safe_boundary(tmp_path):
    auto_analysis.check_cancel(tmp_path)                        # no marker: nothing happens
    (tmp_path / 'cancel.requested').write_text('{}', encoding='utf-8')
    with pytest.raises(auto_analysis.AnalysisError) as raised:
        auto_analysis.check_cancel(tmp_path)
    assert raised.value.code == 'cancelled'


def test_a_fingerprint_mismatch_is_reported_with_the_fields_and_changes_no_verdict(tmp_path):
    path = tmp_path / 'checkpoint.json'
    store = ck.CheckpointStore(path, identity(), now=lambda: 1.0)
    store.begin(workflow_deadline_seconds=100.0, selection_deadline_seconds=50.0)
    info = ck.CheckpointStore(path, identity(graph_fingerprint='x'), now=lambda: 2.0).begin(
        workflow_deadline_seconds=100.0, selection_deadline_seconds=50.0)
    assert auto_analysis.resume_summary(info) == {'mode': 'fresh_after_mismatch', 'resumed': False,
                                                  'mismatch_fields': ['graph_fingerprint'], 'resume_count': 1}


def test_the_run_identity_covers_the_fingerprints_the_spec_requires():
    from test_auto_selector_ranking import two_target_graph
    graph, actions = two_target_graph()
    plan = auto_analysis.workflow_plan({'analysisDepth': 'deep'})
    found = auto_analysis.run_identity({'datasetId': 'UP_1', 'sourceZipSha256': 'ab' * 32, 'configPath': __file__},
                                       graph, actions, plan)
    assert set(found) == set(ck.IDENTITY_FIELDS)
    assert found['analysis_profile'] == 'deep' and found['ladder'] == plan['profile']['ladder']
    assert found['source_zip_sha256'] == 'ab' * 32 and found['graph_fingerprint'] and found['catalog_fingerprint']
    other = auto_analysis.run_identity({'datasetId': 'UP_1', 'sourceZipSha256': 'ab' * 32, 'configPath': __file__},
                                       graph, {}, plan)
    assert other['catalog_fingerprint'] != found['catalog_fingerprint']
