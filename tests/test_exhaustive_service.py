"""GD8: supervising an exhaustive run. It has no absolute workflow deadline; the attempt it announced last must end within its own
finite budget plus the commit margin. A paused run is resumable, a legacy checkpoint is never resumed as an exhaustive one, and a
committed result always beats a kill."""
import json
import subprocess
import sys
import time
from time import perf_counter

import pytest

from rladpath.api import service as api
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_retry_checkpoint import identity

RUN = 'c' * 32
NOW = 1_800_000_000.0


def sleeper():
    return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])


def manifest(**kw):
    return {'run_id': RUN, 'mode': 'auto', 'started_at': '2026-10-28T00:00:00+00:00', 'commit_margin_seconds': 60.0,
            'startup_grace_seconds': 900.0, 'no_absolute_deadline': True, 'selection_strategy': 'auto_exhaustive', **kw}


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    directory = tmp_path / RUN
    directory.mkdir()
    (directory / 'manifest.json').write_text(json.dumps(manifest()), encoding='utf-8')
    yield directory
    with api.V2_LOCK:
        entry = api.AUTO_PROCS.pop(RUN, None)
    if entry is not None and entry[0].poll() is None:
        entry[0].kill(); entry[0].wait(timeout=10)


def beat(directory, *, at, due, margin=60.0, phase='attempt'):
    (directory / 'heartbeat.json').write_text(json.dumps(
        {'at': at, 'phase': phase, 'attempt_deadline_epoch': due, 'attempt_budget_seconds': 16.0, 'commit_margin_seconds': margin}), encoding='utf-8')


def worker(directory, spawned):
    (directory / 'worker.json').write_text(json.dumps({'pid': 1, 'start_token': 't', 'recorded_at_epoch': spawned}), encoding='utf-8')


def test_a_manifest_without_an_absolute_deadline_has_no_deadline_clock(runs):
    assert api._no_absolute_deadline(runs) is True and api._absolute_deadline(runs) is None
    assert api._strategy_fields('standard')['no_absolute_deadline'] is True
    assert api._strategy_fields('deep')['commit_margin_seconds'] == 120.0
    assert api._strategy_fields('standard')['selection_strategy'] == cu.STRATEGY


def test_a_worker_inside_its_announced_attempt_is_left_alone_however_long_the_run_has_lasted(runs):
    worker(runs, NOW - 5 * 3600)                                         # started five hours ago: no absolute deadline applies
    beat(runs, at=NOW - 1, due=NOW + 15)
    expired, _ = api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)
    assert expired is False


def test_an_attempt_that_overruns_its_budget_plus_the_margin_is_expired(runs):
    worker(runs, NOW - 600)
    beat(runs, at=NOW - 100, due=NOW - 30, margin=60.0)
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)[0] is False       # past its budget but within the commit margin
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW + 40)[0] is True


def test_a_heartbeat_from_an_earlier_worker_never_supervises_the_next_one(runs):
    beat(runs, at=NOW - 5000, due=NOW - 4900)
    worker(runs, NOW - 30)                                               # respawned after that heartbeat
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)[0] is False       # startup grace instead
    worker(runs, NOW - 5000)
    (runs / 'heartbeat.json').unlink()
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)[0] is True        # silent past the startup grace


def test_a_worker_with_no_heartbeat_gets_the_startup_grace_then_expires(runs):
    worker(runs, NOW - 100)
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)[0] is False
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW + 900)[0] is True


def overrunning(runs):
    process = sleeper()
    with api.V2_LOCK:
        api.AUTO_PROCS[RUN] = (process, perf_counter())
    worker(runs, time.time() - 2000)
    beat(runs, at=time.time() - 1000, due=time.time() - 900)
    return process


def test_the_enforcer_kills_an_overrunning_exhaustive_worker_and_persists_a_timeout(runs):
    process = overrunning(runs)
    assert api._enforce_auto_timeout(RUN) == 'killed' and process.poll() is not None
    assert json.loads((runs / 'error.json').read_text(encoding='utf-8'))['code'] == 'timeout'


def test_a_result_committed_before_the_kill_is_never_overwritten_by_a_timeout(runs):
    process = overrunning(runs)
    (runs / 'result.json').write_text('{"analysis_level": "path_and_choke_point"}', encoding='utf-8')
    api._enforce_auto_timeout(RUN)
    assert process.poll() is not None and not (runs / 'error.json').exists()


def test_a_spawn_removes_the_previous_workers_heartbeat(runs, monkeypatch):
    beat(runs, at=NOW - 5000, due=NOW + 10 ** 9)
    started = []

    class P:
        pid = None

        def poll(self):
            return None
    monkeypatch.setattr(api.subprocess, 'Popen', lambda *a, **k: started.append(1) or P())
    api._spawn_auto_worker_locked(RUN, runs, {'datasetId': 'DS'})
    with api.V2_LOCK:
        api.AUTO_PROCS.pop(RUN, None)
    assert not (runs / 'heartbeat.json').exists() and started == [1]


def checkpoint(directory, *, strategy=True, status='running', stop_reason=None, saved=NOW):
    ident = {**identity(), **({'selection_strategy': cu.STRATEGY, 'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'f', 'pair_count': 4}}
                              if strategy else {})}
    store = ck.CheckpointStore(directory / 'checkpoint.json', ident, now=lambda: saved)
    store.begin(workflow_deadline_seconds=None if strategy else 14400.0, selection_deadline_seconds=None if strategy else 10800.0)
    if strategy:
        store.note(attempts_committed=7, stop_reason=stop_reason, status=status, strategy=cu.STRATEGY)
    return store


def test_a_paused_exhaustive_run_is_resumable_with_no_remaining_time_limit(runs):
    checkpoint(runs, stop_reason='session_limit', status='paused')
    (runs / 'error.json').write_text(json.dumps({'code': 'paused', 'http': 409, 'message': 'Phiên khảo sát đã dừng'}), encoding='utf-8')
    found = api.classify_run(runs)
    assert found['classification'] == 'resumable' and found['no_absolute_deadline'] is True and found['remaining_seconds'] is None
    assert found['attempts_committed'] == 7 and found['stop_reason'] == 'session_limit'


@pytest.mark.parametrize('code', ['insufficient_disk', 'memory_pressure', 'checkpoint_write_failed', 'search_replay_failed'])
def test_a_resource_error_leaves_a_resumable_run_never_a_failed_or_completed_one(runs, code):
    checkpoint(runs, stop_reason=code, status='resource_error')
    (runs / 'error.json').write_text(json.dumps({'code': code, 'http': 409, 'message': 'Lỗi tài nguyên'}), encoding='utf-8')
    assert api.classify_run(runs)['classification'] == 'resumable'
    row = api._auto_row(runs)
    assert row['status'] == 'resumable' and 'error' not in row and row['pauseReason']['code'] == code


def test_the_watchdog_ages_the_slice_not_the_workflow(runs):
    """Five hours into the run, a worker that announced a slice 10 s ago is fine; the same worker silent past its slice budget is not."""
    worker(runs, NOW - 5 * 3600)
    beat(runs, at=NOW - 10, due=NOW + 20, margin=60.0)
    beat_file = json.loads((runs / 'heartbeat.json').read_text(encoding='utf-8'))
    beat_file.update(phase='attempt', slice=1234, cumulative_states=9_999_999)
    (runs / 'heartbeat.json').write_text(json.dumps(beat_file), encoding='utf-8')
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW)[0] is False
    assert api._watchdog_expired(runs, perf_counter(), now_epoch=NOW + 500)[0] is True


def test_a_paused_run_is_listed_as_resumable_not_failed_and_shows_its_progress(runs):
    checkpoint(runs, stop_reason='session_limit', status='paused')
    (runs / 'error.json').write_text(json.dumps({'code': 'paused', 'http': 409, 'message': 'Phiên khảo sát đã dừng'}), encoding='utf-8')
    (runs / 'exhaustive_progress.json').write_text(json.dumps({'coverage': {'universe_pairs': 40, 'exact_checked': 7}}), encoding='utf-8')
    row = api._auto_row(runs)
    assert row['status'] == 'resumable' and 'error' not in row and row['pauseReason']['code'] == 'paused'
    assert row['selectionStrategy'] == 'auto_exhaustive' and row['noAbsoluteDeadline'] is True
    assert row['surveyCoverage']['exact_checked'] == 7


def test_a_crashed_exhaustive_run_with_a_checkpoint_is_resumable_and_never_deadline_exhausted(runs):
    checkpoint(runs, stop_reason=None)
    found = api.classify_run(runs)
    assert found['classification'] == 'resumable' and found['remaining_seconds'] is None


def test_a_legacy_checkpoint_is_never_resumed_as_an_exhaustive_run(runs):
    checkpoint(runs, strategy=False)
    legacy, problem = ck.read(runs / 'checkpoint.json')
    assert problem is None and legacy['identity'].get('selection_strategy') is None
    current = {**legacy['identity'], 'selection_strategy': cu.STRATEGY,
               'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'f', 'pair_count': 4}}
    assert {m['field'] for m in ck.mismatches(legacy['identity'], current)} == {'selection_strategy', 'candidate_universe'}


def test_a_legacy_run_without_the_new_manifest_fields_keeps_its_absolute_deadline(runs):
    (runs / 'manifest.json').write_text(json.dumps({'run_id': RUN, 'mode': 'auto', 'started_at': '2026-10-28T00:00:00+00:00',
                                                    'analysis_depth': 'deep', 'workflow_deadline_seconds': 14400.0,
                                                    'commit_margin_seconds': 120.0}), encoding='utf-8')
    assert api._no_absolute_deadline(runs) is False and api._absolute_deadline(runs) is not None
