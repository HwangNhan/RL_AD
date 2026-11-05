"""GD4.1: watchdog and orphan supervision take their authority from the PERSISTED clock and cancel marker."""
import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

import pytest

from rladpath.api import service as api
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_retry_checkpoint import identity

RUN = 'e' * 32


def sleeper():
    return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    (tmp_path / RUN).mkdir()
    with api._ORPHAN_LOCK:
        api._ORPHANS.clear()
    yield tmp_path
    with api.V2_LOCK:
        entry = api.AUTO_PROCS.pop(RUN, None)
    if entry is not None and entry[0].poll() is None:
        entry[0].kill(); entry[0].wait(timeout=10)
    with api._ORPHAN_LOCK:
        api._ORPHANS.clear()


@pytest.fixture
def spawned():
    made = []
    yield made
    for process in made:
        if process.poll() is None:
            process.kill(); process.wait(timeout=10)


def deep_manifest(runs, started_epoch=None, *, with_clock=True):
    manifest = {'run_id': RUN, 'dataset_id': 'UP_1', **api._depth_fields('deep')}
    if with_clock:
        manifest['started_at'] = iso(started_epoch if started_epoch is not None else time.time())
    api._write_manifest(runs / RUN, manifest)


def checkpoint(runs, deadline_at):
    path = runs / RUN / 'checkpoint.json'
    store = ck.CheckpointStore(path, identity(), now=lambda: deadline_at - 14400.0)
    store.begin(workflow_deadline_seconds=14400.0, selection_deadline_seconds=10800.0)
    return deadline_at


def register_popen(process, age=0.0):
    with api.V2_LOCK:
        api.AUTO_PROCS[RUN] = (process, time.perf_counter() - age)


def own_as_orphan(runs, process):
    api._write_worker_record(runs / RUN, process)


def cancel_marker(runs, age):
    (runs / RUN / 'cancel.requested').write_text(json.dumps({'requested_at_epoch': time.time() - age}), encoding='utf-8')


def wait_dead(process):
    process.wait(timeout=10)


def gone(process):
    try:
        process.wait(timeout=10)
        return True
    except subprocess.TimeoutExpired:
        return False


# ------------------------------------------------------------------------------------- 1. persisted deadline


def test_a_resumed_worker_with_30_seconds_left_gets_deadline_plus_margin_not_a_fresh_window(runs, spawned):
    deep_manifest(runs)
    deadline = checkpoint(runs, time.time() + 30)
    process = sleeper(); spawned.append(process)
    register_popen(process, age=0.0)                                   # a brand-new Popen: its own clock says "just started"
    assert api._enforce_auto_timeout(RUN, now_epoch=deadline + 100) is None          # inside the 120 s commit margin
    assert process.poll() is None
    assert api._enforce_auto_timeout(RUN, now_epoch=deadline + 121) == 'killed'      # NOT 14 520 s later
    wait_dead(process)
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'timeout'


def test_an_owned_resumed_worker_past_deadline_plus_margin_is_stopped(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() - 200)
    process = sleeper(); spawned.append(process)
    register_popen(process, age=1.0)
    assert api._enforce_auto_timeout(RUN) == 'killed'
    wait_dead(process)


def test_the_persisted_clock_beats_the_popen_clock_in_both_directions(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() + 5000)
    process = sleeper(); spawned.append(process)
    register_popen(process, age=api.AUTO_TIMEOUT_SECONDS + 99999)      # the old rule would kill this at once
    assert api._enforce_auto_timeout(RUN) is None and process.poll() is None


def test_without_a_checkpoint_the_manifest_clock_is_used(runs, spawned):
    deep_manifest(runs, started_epoch=time.time() - 14400 - 300)       # deadline passed 300 s ago, margin 120 s
    process = sleeper(); spawned.append(process)
    register_popen(process, age=1.0)
    assert api._enforce_auto_timeout(RUN) == 'killed'


def test_a_manifest_clock_that_has_time_left_protects_a_worker(runs, spawned):
    deep_manifest(runs, started_epoch=time.time() - 100)
    process = sleeper(); spawned.append(process)
    register_popen(process, age=api.AUTO_TIMEOUT_SECONDS + 5000)
    assert api._enforce_auto_timeout(RUN) is None


def test_an_old_artifact_without_any_absolute_clock_keeps_the_compatible_fallback(runs, spawned):
    api._write_manifest(runs / RUN, {'run_id': RUN, 'dataset_id': 'UP_1'})
    process = sleeper(); spawned.append(process)
    register_popen(process, age=api.AUTO_TIMEOUT_SECONDS + 5)
    assert api._enforce_auto_timeout(RUN) == 'killed'


def test_the_workflow_deadline_and_margin_are_unchanged():
    fields = api._depth_fields('deep')
    assert fields['workflow_deadline_seconds'] == 14400.0 and fields['commit_margin_seconds'] == 120.0


def test_resume_is_refused_and_nothing_is_spawned_when_the_deadline_has_passed(runs, monkeypatch):
    deep_manifest(runs)
    checkpoint(runs, time.time() - 5)
    (runs / RUN / 'request.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(api.subprocess, 'Popen', lambda *a, **k: pytest.fail('must not spawn'))
    with pytest.raises(api.HTTPException) as refusal:
        api.resume_auto_run(RUN)
    assert refusal.value.status_code == 409


# ------------------------------------------------------------------------------------- 2. orphan supervision


def test_a_restart_recognises_a_live_orphan_and_registers_it_for_supervision(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    done = api.recover_runs()
    assert done[RUN]['classification'] == 'running_orphan'
    assert RUN in api._orphan_ids() and process.poll() is None
    assert not (runs / RUN / 'error.json').exists()


def test_the_watchdog_tick_supervises_registered_orphans(runs, monkeypatch):
    seen = []
    monkeypatch.setattr(api, '_supervise_orphan', lambda run_id, **kw: seen.append(run_id))
    api._register_orphan(RUN)
    api._watchdog_tick()
    assert RUN in seen


def test_an_orphan_past_its_persisted_deadline_is_killed_and_dropped(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() - 500)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    api._register_orphan(RUN)
    assert api._supervise_orphan(RUN) == 'killed'
    assert gone(process)                                              # confirmed gone before anything is persisted
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'timeout'
    assert RUN not in api._orphan_ids()


def test_an_orphan_inside_its_deadline_is_left_alone_and_stays_supervised(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() + 5000)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    api._register_orphan(RUN)
    assert api._supervise_orphan(RUN) is None and process.poll() is None and RUN in api._orphan_ids()


# ------------------------------------------------------------------------------------- 3. orphan cancel


def test_a_cancel_marker_with_a_live_orphan_is_cancelling_not_cancelled(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    cancel_marker(runs, age=5)
    assert api.classify_run(runs / RUN)['classification'] == 'cancelling_orphan'
    api.recover_runs()
    assert not (runs / RUN / 'error.json').exists() and process.poll() is None     # no false terminal "cancelled"
    row = api._auto_row(runs / RUN)
    assert row['status'] == 'running' and row['cancelRequested'] is True
    assert row['recovery']['classification'] == 'cancelling_orphan'


def test_an_orphan_cancel_before_the_grace_period_is_not_killed(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    cancel_marker(runs, age=10)
    api._register_orphan(RUN)
    assert api._supervise_orphan(RUN) is None and process.poll() is None and RUN in api._orphan_ids()


def test_an_orphan_cancel_after_the_grace_period_kills_exactly_that_process_then_persists_cancelled(runs, spawned):
    deep_manifest(runs)
    mine, bystander = sleeper(), sleeper()
    spawned.extend([mine, bystander])
    own_as_orphan(runs, mine)
    cancel_marker(runs, age=api.CANCEL_GRACE_SECONDS + 5)
    api._register_orphan(RUN)
    assert api._supervise_orphan(RUN) == 'killed'
    assert gone(mine) and bystander.poll() is None
    assert json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))['code'] == 'cancelled'
    assert api.classify_run(runs / RUN)['classification'] == 'cancelled' and RUN not in api._orphan_ids()


def test_a_reused_pid_or_wrong_token_is_never_killed_and_is_dropped(runs, spawned):
    deep_manifest(runs)
    mine, stranger = sleeper(), sleeper()
    spawned.extend([mine, stranger])
    own_as_orphan(runs, mine)
    record = json.loads((runs / RUN / 'worker.json').read_text(encoding='utf-8'))
    (runs / RUN / 'worker.json').write_text(json.dumps({**record, 'pid': stranger.pid}), encoding='utf-8')
    cancel_marker(runs, age=api.CANCEL_GRACE_SECONDS + 500)
    checkpoint(runs, time.time() - 9999)
    api._register_orphan(RUN)
    api._supervise_orphan(RUN)
    assert stranger.poll() is None and mine.poll() is None
    assert RUN not in api._orphan_ids()


def test_a_result_committed_before_the_kill_wins(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    cancel_marker(runs, age=api.CANCEL_GRACE_SECONDS + 500)
    (runs / RUN / 'result.json').write_text('{"analysis_level": "path_and_choke_point"}', encoding='utf-8')
    api._register_orphan(RUN)
    api._supervise_orphan(RUN)
    assert process.poll() is None and not (runs / RUN / 'error.json').exists()
    assert RUN not in api._orphan_ids()


def test_an_orphan_that_disappears_by_itself_is_dropped_from_supervision(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    api._register_orphan(RUN)
    process.kill(); wait_dead(process)
    assert api._supervise_orphan(RUN) == 'gone'
    assert RUN not in api._orphan_ids()


def test_a_terminal_error_removes_the_run_from_supervision_without_killing(runs, spawned):
    deep_manifest(runs)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    (runs / RUN / 'error.json').write_text(json.dumps({'code': 'timeout'}), encoding='utf-8')
    api._register_orphan(RUN)
    api._supervise_orphan(RUN)
    assert RUN not in api._orphan_ids() and process.poll() is None


def test_supervision_is_idempotent(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() - 500)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    api._register_orphan(RUN); api._register_orphan(RUN)
    assert api._orphan_ids().count(RUN) == 1
    api._supervise_orphan(RUN)
    assert api._supervise_orphan(RUN) in (None, 'gone', 'done')   # a verdict is already persisted: nothing more to do


def test_a_cooperative_cancel_still_reads_as_cancelled_once_the_worker_is_gone(runs):
    deep_manifest(runs)
    cancel_marker(runs, age=5)
    assert api.classify_run(runs / RUN)['classification'] == 'cancelled'


# ------------------------------------------------------------------------------------- 4. no deadlock


def test_orphan_supervision_does_not_need_v2_lock(runs, spawned):
    deep_manifest(runs)
    checkpoint(runs, time.time() - 500)
    process = sleeper(); spawned.append(process)
    own_as_orphan(runs, process)
    api._register_orphan(RUN)
    finished = []
    with api.V2_LOCK:                                                  # another request holds the big lock
        worker = threading.Thread(target=lambda: finished.append(api._supervise_orphans()))
        worker.start(); worker.join(timeout=15)
        assert not worker.is_alive(), 'orphan supervision blocked on V2_LOCK'
    assert finished and gone(process)
