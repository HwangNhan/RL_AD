"""GD10.1 C: a durable, fair scheduler. A window used to finish only when EVERY candidate in it was concluded, so one candidate that needs a very long
analysis held its window -- and every window after it -- forever. Now a candidate that has used its quantum is PARKED (kept, never dropped, never read as a
negative), the survey moves on, and parked candidates come back in a later EPOCH with a larger quantum. The epoch and the window cursor are on disk.

The engines here are stand-ins that need a chosen number of slices, so the tests are about scheduling only; no dataset and no search is involved.
"""
import json
from pathlib import Path


def sched(path):
    return json.loads(Path(path).read_text())['body']

import pytest

from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import windowed_survey as ws
from test_auto_exhaustive import default_prescreen
from test_auto_exhaustive_continuous import PROFILE, finished, pair, runner, universe_of
from test_resumable_search import layered
from test_windowed_survey import case

WINDOW = 25


class Engine:
    """Needs `need` slices; its progress lives in its own directory, so a new process continues where the old one stopped."""

    def __init__(self, directory, need, log, digest):
        self.dir, self.need, self.log, self.digest = Path(directory), need, log, digest
        self.dir.mkdir(parents=True, exist_ok=True)

    def run_slice(self, max_states, max_seconds):
        marker = self.dir / 'n.json'
        n = (json.loads(marker.read_text())['n'] if marker.exists() else 0) + 1
        marker.write_text(json.dumps({'n': n}))
        self.log.append((self.digest, n))
        done = n >= self.need
        return {'status': 'complete_unreachable' if done else 'paused_for_next_slice', 'slice': n, 'states_in_slice': 1, 'cumulative_states': n,
                'frontier_size': 0 if done else 1}


def factory(needs, log, default=1):
    return lambda pair_, directory, band: Engine(directory, needs.get(pair_['digest'], default), log, pair_['digest'])


def windowed(tmp_path, graph, actions, lazy, needs, log, **kw):
    return ws.WindowedSurvey(graph, actions, PROFILE, universe=lazy, window_size=kw.pop('window_size', WINDOW), gate=None,
                             budgets={'max_states_per_pair': 1, 'max_distance': 10}, search_factory=factory(needs, log), classify_fn=finished,
                             prescreen_fn=default_prescreen, workdir=tmp_path, park_after_slices=kw.pop('park_after_slices', 4), **kw)


def digests_in_order(lazy):
    order = lazy.structural_index(10).order
    return [lazy.pair_at(int(p))['digest'] for p in order]


# ------------------------------------------------------------------------------------- 7. a heavy candidate does not block a light one
def test_a_heavy_candidate_does_not_block_the_light_ones_of_its_own_window(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    log = []
    survey = windowed(tmp_path, graph, actions, lazy, {order[0]: 10 ** 6}, log, cancel_check=lambda: len(log) > 400)
    result = survey.run()
    light_done = {d for d, n in log if d != order[0] and n >= 1}
    assert len(light_done) == len(lazy) - 1, 'every light candidate must have been analysed although the first candidate never finishes'
    assert result['coverage']['complete_unreachable'] >= len(lazy) - 1
    heavy_slices = max(n for d, n in log if d == order[0])
    assert heavy_slices >= 4, 'the heavy candidate keeps its turns; it is parked, not dropped'


def test_a_heavy_candidate_never_takes_more_than_its_quantum_in_one_epoch(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    log = []
    windowed(tmp_path, graph, actions, lazy, {order[0]: 10 ** 6}, log, park_after_slices=4, cancel_check=lambda: len(log) > 300).run()
    scheduler = sched(next(tmp_path.rglob('scheduler.json')))
    heavy = [n for d, n in log if d == order[0]]
    allowed = 4 * ex.PARK_GROWTH ** (scheduler['epoch'] + 1)
    assert max(heavy) <= allowed, (max(heavy), scheduler)


# ------------------------------------------------------------------------------------- 8. the cursor passes the first window
def test_the_candidates_after_the_first_window_are_run_while_the_first_window_still_has_a_parked_candidate(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    assert len(lazy) > 2 * WINDOW
    log = []
    result = windowed(tmp_path, graph, actions, lazy, {order[0]: 10 ** 6}, log, cancel_check=lambda: len(log) > 500).run()
    last_window = set(order[WINDOW * 2:])
    assert last_window <= {d for d, _ in log}, 'candidates beyond the second window were never reached'
    assert result['windowing']['windows_done'] >= 2


def test_the_lowest_priority_candidate_is_run_before_a_heavy_high_priority_one_finishes(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    log = []
    windowed(tmp_path, graph, actions, lazy, {order[0]: 40}, log).run()
    first_of_last = next(i for i, (d, _) in enumerate(log) if d == order[-1])
    heavy_end = max(i for i, (d, _) in enumerate(log) if d == order[0])
    assert first_of_last < heavy_end, 'the lowest-priority candidate had to wait for the heaviest high-priority one'


def test_every_parked_candidate_is_eventually_finished_and_nothing_is_lost(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    needs = {order[0]: 40, order[3]: 25, order[WINDOW + 2]: 90}
    log = []
    result = windowed(tmp_path, graph, actions, lazy, needs, log).run()
    cov = result['coverage']
    assert result['status'] == 'complete' and cov['fully_surveyed'] is True and cov['pending'] == 0 and cov['parked_heavy'] == 0
    assert cov['complete_unreachable'] == len(lazy) == cov['exact_checked']
    for digest, need in needs.items():
        assert max(n for d, n in log if d == digest) == need, 'a parked candidate must finish with exactly the slices it needs, none repeated'
    assert len(log) == len(set(log)), 'a slice was run twice'


# ------------------------------------------------------------------------------------- 9. pause and resume keep the cursor
def test_a_pause_in_a_later_epoch_resumes_in_that_epoch_without_repeating_a_slice(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    needs = {order[0]: 60, order[WINDOW + 1]: 45}
    log = []
    stop = {'now': False}

    def paused():
        scheduler = next(tmp_path.rglob('scheduler.json'), None)
        return stop['now'] or (scheduler is not None and sched(scheduler)['epoch'] >= 1 and len(log) > 5)
    first = windowed(tmp_path, graph, actions, lazy, needs, log, cancel_check=paused).run()
    assert first['status'] == 'cancelled' and first['coverage']['fully_surveyed'] is False
    at_pause = sched(next(tmp_path.rglob('scheduler.json')))
    assert at_pause['epoch'] >= 1
    seen = len(log)
    second = windowed(tmp_path, graph, actions, lazy, needs, log, resume_info={'mode': 'resumed'}).run()
    assert second['status'] == 'complete' and second['coverage']['fully_surveyed'] is True
    assert len(log) == len(set(log)), 'a slice already run before the pause was run again'
    assert all(n > 0 for _, n in log[seen:]) and log[seen][0] in needs, 'the resume did not continue with the parked candidates'
    assert sched(next(tmp_path.rglob('scheduler.json')))['epoch'] >= at_pause['epoch']


def test_the_scheduler_file_records_the_epoch_and_the_window_cursor(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    log = []
    windowed(tmp_path, graph, actions, lazy, {order[0]: 30}, log).run()
    body = sched(next(tmp_path.rglob('scheduler.json')))
    assert {'epoch', 'window', 'windows_total', 'park_after_slices'} <= set(body) and body['epoch'] >= 1


# ------------------------------------------------------------------------------------- 10. an early adaptive candidate loses no coverage
def test_an_early_conclusive_candidate_does_not_change_the_coverage_of_the_rest(tmp_path):
    graph, actions, lazy = case()
    order = digests_in_order(lazy)
    needs = {order[1]: 30}
    log = []
    with_early = windowed(tmp_path / 'a', graph, actions, lazy, needs, log).run()
    plain = windowed(tmp_path / 'b', graph, actions, lazy, {}, []).run()
    for key in ('universe_pairs', 'exact_checked', 'pending', 'not_evaluated', 'fully_surveyed'):
        assert with_early['coverage'][key] == plain['coverage'][key], key
    assert with_early['coverage']['complete_unreachable'] == len(lazy)


# ------------------------------------------------------------------------------------- the same rule without windows
def test_without_windows_a_heavy_candidate_is_parked_and_comes_back_in_a_later_epoch(tmp_path):
    graph, actions, _, _ = layered(4, 3)
    pairs = [pair(i, 'L0_0', 'T') for i in range(6)]
    log = []
    needs = {pairs[0]['digest']: 30}
    survey, _ = runner(graph, actions, pairs, None, workdir=tmp_path, persist=True, park_after_slices=3)
    survey.search_factory = factory(needs, log)
    result = survey.run()
    assert result['status'] == 'complete' and result['coverage']['complete_unreachable'] == 6 and result['coverage']['parked_heavy'] == 0
    light_last = max(i for i, (d, _) in enumerate(log) if d != pairs[0]['digest'])
    heavy_end = max(i for i, (d, _) in enumerate(log) if d == pairs[0]['digest'])
    assert light_last < heavy_end
    assert sched(tmp_path / 'scheduler.json')['epoch'] >= 1


# ------------------------------------------------------------------------------------- GD10.2 completion lane
class StagedEngine:
    """The first candidate reaches gate after one slice and needs two gate/choke slices.

    Other candidates are deliberately slow.  A bounded completion lane should finish
    the first candidate without waiting for a complete round through the slow queue.
    """

    def __init__(self, directory, digest, log, fast):
        self.directory, self.digest, self.log, self.fast = Path(directory), digest, log, fast
        self.directory.mkdir(parents=True, exist_ok=True)

    def run_slice(self, max_states, max_seconds):
        marker = self.directory / 'stage.json'
        n = (json.loads(marker.read_text())['n'] if marker.exists() else 0) + 1
        marker.write_text(json.dumps({'n': n}))
        self.log.append((self.digest, n))
        if self.fast:
            complete = n >= 3
            stage = 'done' if complete else ('adaptive_gate' if n == 1 else 'choke_points')
            return {'status': 'complete_reachable' if complete else 'paused_for_next_slice', 'slice': n,
                    'states_in_slice': 1, 'cumulative_states': n, 'frontier_size': 0,
                    'reachable': True, 'reachability_complete': True, 'routes_complete': True,
                    'adaptive_gate_complete': n >= 2, 'adaptive_gate_pass': True if n >= 2 else None,
                    'adaptive_gate_reasons': [], 'choke_complete': complete,
                    'choke_point_count': 1 if complete else None, 'hard_choke_point_count': 1 if complete else None,
                    'shared_branching_states': 1, 'route_count': 1, 'candidate_analysis_complete': complete,
                    'stage': stage, 'representative_route_count': 1, 'raw_route_count': None,
                    'raw_route_enumeration_complete': False, 'equivalence_contract_version': 'representative_routes_v1',
                    'route_coverage': 'representative_complete', 'completion_contract': {}}
        return {'status': 'paused_for_next_slice', 'slice': n, 'states_in_slice': 1,
                'cumulative_states': n, 'frontier_size': 1}


class NeverCompletesGate(StagedEngine):
    def run_slice(self, max_states, max_seconds):
        marker = self.directory / 'stage.json'
        n = (json.loads(marker.read_text())['n'] if marker.exists() else 0) + 1
        marker.write_text(json.dumps({'n': n}))
        self.log.append((self.digest, n))
        return {'status': 'paused_for_next_slice', 'slice': n, 'states_in_slice': 1, 'cumulative_states': n, 'frontier_size': 0,
                'reachable': True, 'reachability_complete': True, 'routes_complete': True,
                'adaptive_gate_complete': False, 'adaptive_gate_pass': None, 'adaptive_gate_reasons': [], 'choke_complete': False,
                'choke_point_count': None, 'hard_choke_point_count': None, 'shared_branching_states': 1, 'route_count': 1,
                'candidate_analysis_complete': False, 'stage': 'adaptive_gate', 'representative_route_count': 1,
                'raw_route_count': None, 'raw_route_enumeration_complete': False,
                'equivalence_contract_version': 'representative_routes_v1', 'route_coverage': 'representative_complete',
                'completion_contract': {}}


def test_completion_lane_finishes_a_near_complete_candidate_before_the_slow_round(tmp_path):
    graph, actions, lazy = case()
    log = []
    first = {'digest': None}

    def staged_factory(pair_, directory, band):
        if first['digest'] is None:
            first['digest'] = pair_['digest']
        return StagedEngine(directory, pair_['digest'], log, pair_['digest'] == first['digest'])

    survey = ws.WindowedSurvey(
        graph, actions, PROFILE, universe=lazy, window_size=WINDOW, gate=None,
        budgets={'max_states_per_pair': 1, 'max_distance': 10}, search_factory=staged_factory,
        classify_fn=finished, prescreen_fn=default_prescreen, workdir=tmp_path,
        park_after_slices=20, cancel_check=lambda: len(log) > 30)
    survey.run()

    assert log[:3] == [(first['digest'], 1), (first['digest'], 2), (first['digest'], 3)]
    assert any(digest != first['digest'] for digest, _ in log[3:]), 'the bounded lane must return to the general queue'


def test_each_completion_lane_slice_refreshes_its_finite_watchdog_deadline(tmp_path):
    graph, actions, lazy = case()
    log, beats, first = [], [], {'digest': None}

    def staged_factory(pair_, directory, band):
        if first['digest'] is None:
            first['digest'] = pair_['digest']
        return StagedEngine(directory, pair_['digest'], log, pair_['digest'] == first['digest'])

    survey = ws.WindowedSurvey(
        graph, actions, PROFILE, universe=lazy, window_size=WINDOW, gate=None,
        budgets={'max_states_per_pair': 1, 'max_distance': 10}, search_factory=staged_factory,
        classify_fn=finished, prescreen_fn=default_prescreen, workdir=tmp_path,
        park_after_slices=20, heartbeat=beats.append, cancel_check=lambda: len(log) > 5)
    survey.run()
    lane = [beat for beat in beats if beat.get('subtask') == 'completion_lane']
    assert len(lane) >= 2
    assert all(isinstance(beat.get('attempt_deadline_epoch'), (int, float)) for beat in lane)


def test_bootstrap_completion_lane_is_bounded_when_the_first_candidate_never_finishes(tmp_path):
    graph, actions, lazy = case()
    log = []
    first = {'digest': None}

    def never_factory(pair_, directory, band):
        if first['digest'] is None:
            first['digest'] = pair_['digest']
        return NeverCompletesGate(directory, pair_['digest'], log, False)

    survey = ws.WindowedSurvey(
        graph, actions, PROFILE, universe=lazy, window_size=WINDOW, gate=None,
        budgets={'max_states_per_pair': 1, 'max_distance': 10}, search_factory=never_factory,
        classify_fn=finished, prescreen_fn=default_prescreen, workdir=tmp_path,
        park_after_slices=100, cancel_check=lambda: len(log) > ex.FIRST_COMPLETION_BURST_SLICES + 4)
    survey.run()
    assert log[:ex.FIRST_COMPLETION_BURST_SLICES] == [(first['digest'], n) for n in range(1, ex.FIRST_COMPLETION_BURST_SLICES + 1)]
    assert any(digest != first['digest'] for digest, _ in log), 'bootstrap lane must yield even without a completion'
