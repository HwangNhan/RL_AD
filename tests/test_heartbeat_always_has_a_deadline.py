"""GD10 invariant found by the live acceptance run, stated in general terms:

    A worker that keeps announcing progress must never be killed by the START-UP grace; every heartbeat it writes carries a finite deadline.

The first full live run was stopped by the watchdog after exactly the start-up grace (900 s) although the worker was healthy and committing every few seconds:
the `commit` heartbeat carried no deadline, replaced the previous attempt's deadline in `heartbeat.json`, and the supervisor then fell back to the start-up grace.
No dataset is involved; the reproduction below uses synthetic runs only.
"""
import json
from time import perf_counter

import pytest

from rladpath.api import service as api
from test_auto_exhaustive_continuous import PROFILE
from test_resumable_routes import merge_graph
from test_survey_full_analysis import pairs_of, survey
from test_windowed_survey import case as windowed_case, survey as windowed_survey

RUN = 'e' * 32
NOW = 1_800_000_000.0


def beats_of(factory):
    beats = []
    factory(beats.append)
    return beats


def test_every_heartbeat_of_a_full_analysis_survey_carries_a_finite_deadline(tmp_path):
    graph, actions, _, _ = merge_graph()
    beats = beats_of(lambda sink: survey(tmp_path, graph, actions, pairs_of(), heartbeat=sink).run())
    assert beats and {'start', 'prescreen', 'attempt', 'commit'} <= {b['phase'] for b in beats}
    missing = [b['phase'] for b in beats if not isinstance(b.get('attempt_deadline_epoch'), (int, float))]
    assert not missing, f'heartbeats without a deadline: {sorted(set(missing))}'


def test_every_heartbeat_of_a_windowed_survey_carries_a_finite_deadline(tmp_path):
    graph, actions, lazy = windowed_case()
    beats = beats_of(lambda sink: windowed_survey(tmp_path, graph, actions, lazy, [], heartbeat=sink, window_size=60).run())
    assert len(beats) > 10 and all(isinstance(b.get('attempt_deadline_epoch'), (int, float)) for b in beats)


def test_every_heartbeat_of_a_survey_with_the_shared_prepass_carries_a_finite_deadline(tmp_path):
    from test_resumable_search import layered
    from test_survey_full_analysis import deep_pairs
    from test_auto_exhaustive_continuous import TASK
    graph, actions, _, _ = layered(5, 3)
    beats = beats_of(lambda sink: survey(tmp_path, graph, actions, deep_pairs(), heartbeat=sink, shared=True, shared_task=TASK).run())
    assert any(b.get('subtask') == 'shared_traversal' for b in beats)
    assert all(isinstance(b.get('attempt_deadline_epoch'), (int, float)) for b in beats)


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    directory = tmp_path / RUN
    directory.mkdir()
    (directory / 'manifest.json').write_text(json.dumps({'run_id': RUN, 'mode': 'auto', 'started_at': '2026-10-28T00:00:00+00:00', 'commit_margin_seconds': 60.0,
                                                         'startup_grace_seconds': 900.0, 'no_absolute_deadline': True}), encoding='utf-8')
    (directory / 'worker.json').write_text(json.dumps({'pid': 1, 'start_token': 't', 'recorded_at_epoch': NOW - 6 * 3600}), encoding='utf-8')
    return directory


@pytest.mark.parametrize('phase', ['commit', 'start', 'prescreen', 'idle'])
def test_a_fresh_heartbeat_without_a_deadline_is_never_read_as_the_startup_grace(runs, phase):
    """Defence in depth: even a heartbeat written by an older worker (no deadline) keeps a live worker alive for a bounded allowance after its own timestamp."""
    (runs / 'heartbeat.json').write_text(json.dumps({'at': NOW - 30, 'phase': phase, 'commit_margin_seconds': 60.0}), encoding='utf-8')
    assert api._heartbeat_expired(runs, now_epoch=NOW)[0] is False                  # six hours after the spawn, a beat 30 s old is alive


def test_a_silent_worker_is_still_expired_after_the_allowance(runs):
    (runs / 'heartbeat.json').write_text(json.dumps({'at': NOW - 3600, 'phase': 'commit', 'commit_margin_seconds': 60.0}), encoding='utf-8')
    assert api._heartbeat_expired(runs, now_epoch=NOW)[0] is True


def test_a_run_that_only_ever_writes_commit_beats_survives_many_hours(runs):
    for hours in (1, 5, 11):
        now = NOW + hours * 3600
        (runs / 'heartbeat.json').write_text(json.dumps({'at': now - 20, 'phase': 'commit', 'attempt_deadline_epoch': now + 100, 'commit_margin_seconds': 60.0}), encoding='utf-8')
        assert api._heartbeat_expired(runs, now_epoch=now)[0] is False
