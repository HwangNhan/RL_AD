"""GD9: surveying a universe that is too large to hold as a list. The pairs are taken from the lazy universe in structural order, one WINDOW at a
time; a window is a complete exhaustive survey of its own (journal, prescreen cache, one resumable search per candidate), and finished windows are
sealed and never run again. Nothing is dropped: the windows partition the whole universe."""
import math

import pytest

from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import lazy_universe as lu
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2 import retry_checkpoint as ck
from rladpath.experiment_v2 import windowed_survey as ws
from test_auto_exhaustive import default_prescreen
from test_auto_exhaustive_continuous import PROFILE, TASK, finished
from test_resumable_search import env_for, layered
from test_retry_checkpoint import identity

NOW = 1_800_000_000.0
WINDOW = 25


def case():
    graph, actions, _, _ = layered(4, 3)
    return graph, actions, lu.build_lazy_universe(graph, actions)


def make(graph, actions, expansions, **kw):
    def build(pair, directory, band):
        env = env_for(graph, actions, pair['entry'], pair['target'], pair['horizon'])
        return rs.ResumableSearch(env, directory, task=TASK, priority_band=band,
                                  on_expand=lambda key, d=pair['digest']: expansions.append((d, key)), **kw)
    return build


def survey(tmp_path, graph, actions, lazy, expansions, *, factory_kw=None, store=None, resume_info=None, **kw):
    return ws.WindowedSurvey(graph, actions, kw.pop('profile', PROFILE), universe=lazy, window_size=kw.pop('window_size', WINDOW), gate=None,
                             budgets={'max_states_per_pair': 1, 'max_distance': 10}, search_factory=make(graph, actions, expansions, **(factory_kw or {})),
                             classify_fn=finished, prescreen_fn=default_prescreen, workdir=tmp_path, store=store, resume_info=resume_info, **kw)


def test_every_window_is_surveyed_and_the_windows_partition_the_whole_universe(tmp_path):
    graph, actions, lazy = case()
    result = survey(tmp_path, graph, actions, lazy, []).run()
    cov = result['coverage']
    assert result['status'] == 'complete' and cov['universe_pairs'] == len(lazy) > WINDOW
    assert cov['exact_checked'] == len(lazy) and cov['not_evaluated'] == 0 and cov['pending'] == 0 and cov['fully_surveyed'] is True
    assert cov['complete_reachable'] + cov['complete_unreachable'] == len(lazy)
    assert result['windowing'] == {'window_size': WINDOW, 'windows_total': math.ceil(len(lazy) / WINDOW), 'windows_done': math.ceil(len(lazy) / WINDOW)}
    assert result['best'] is not None and result['best_is_final'] is True and result['best_so_far_is_provisional'] is False


def test_windows_follow_the_structural_order_and_never_hold_more_than_the_window(tmp_path, monkeypatch):
    graph, actions, lazy = case()
    sizes, firsts = [], []
    original = ex.ExhaustiveSurvey.__init__

    def spy(self, *args, **kw):
        pairs = kw['universe']['pairs']
        sizes.append(len(pairs))
        firsts.append(pairs[0]['digest'])
        return original(self, *args, **kw)
    monkeypatch.setattr(ex.ExhaustiveSurvey, '__init__', spy)
    survey(tmp_path, graph, actions, lazy, []).run()
    assert max(sizes) <= WINDOW and sum(sizes) == len(lazy)
    order = lazy.structural_index(10).order
    assert firsts[0] == lazy.pair_at(order[0])['digest'] and firsts[1] == lazy.pair_at(order[WINDOW])['digest']


def test_a_cancel_leaves_the_rest_pending_and_a_resume_does_not_run_a_finished_window_again(tmp_path):
    graph, actions, lazy = case()
    seen, shared = {'n': 0}, []
    first = survey(tmp_path, graph, actions, lazy, shared, cancel_check=lambda: seen['n'] >= 40)
    original = first.search_factory

    def counting(*a, **k):
        engine = original(*a, **k)
        run_slice = engine.run_slice
        engine.run_slice = lambda *x, **y: (seen.__setitem__('n', seen['n'] + 1), run_slice(*x, **y))[1]
        return engine
    first.search_factory = counting
    cancelled = first.run()
    assert cancelled['status'] == 'cancelled' and cancelled['coverage']['pending'] > 0 and cancelled['coverage']['fully_surveyed'] is False
    assert cancelled['windowing']['windows_done'] < cancelled['windowing']['windows_total']
    assert cancelled['best_so_far_is_provisional'] is True and cancelled['best_is_final'] is False
    done_before = cancelled['windowing']['windows_done']
    before = len(shared)
    again = survey(tmp_path, graph, actions, lazy, shared).run()
    assert again['status'] == 'complete' and again['coverage']['fully_surveyed'] is True and again['coverage']['exact_checked'] == len(lazy)
    assert len(set(shared)) == len(shared), 'a state was expanded twice across the cancel and the resume'
    assert len(shared) > before and done_before >= 0


def test_a_resource_error_in_a_window_stops_the_whole_survey_and_concludes_nothing(tmp_path):
    graph, actions, lazy = case()
    result = survey(tmp_path, graph, actions, lazy, [], factory_kw={'resources': {'free_bytes': lambda: 1}}).run()
    assert result['status'] == 'resource_error' and result['stop_reason'] == 'insufficient_disk'
    assert result['coverage']['complete_unreachable'] == 0 and result['coverage']['fully_surveyed'] is False
    assert result['resource_error']['resumable'] is True and result['windowing']['windows_done'] == 0


def test_the_progress_fraction_covers_the_whole_universe_and_never_goes_back(tmp_path):
    graph, actions, lazy = case()
    fractions = []
    survey(tmp_path, graph, actions, lazy, [], on_progress=lambda r: fractions.append(r['fraction'])).run()
    assert fractions == sorted(fractions) and fractions[-1] == 1.0 and 0 < fractions[len(fractions) // 2] < 1


def test_a_corrupt_window_marker_is_refused(tmp_path):
    graph, actions, lazy = case()
    survey(tmp_path, graph, actions, lazy, []).run()
    marker = next((tmp_path / 'windows').glob('*/w*/window_done.json'))
    marker.write_bytes(marker.read_bytes()[:30])
    with pytest.raises(ck.CheckpointError):
        survey(tmp_path, graph, actions, lazy, []).run()


def test_a_survey_of_another_universe_never_reuses_the_windows(tmp_path):
    graph, actions, lazy = case()
    survey(tmp_path, graph, actions, lazy, []).run()
    other_graph, other_actions, _, _ = layered(3, 3)
    other = lu.build_lazy_universe(other_graph, other_actions)
    expansions = []
    result = survey(tmp_path, other_graph, other_actions, other, expansions, resume_info={'mode': 'fresh'}).run()
    assert result['coverage']['exact_checked'] == len(other) and result['resumed'] is False and expansions
