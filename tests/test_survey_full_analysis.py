"""GD9.1: the exhaustive survey with FULL candidate analysis. A pair whose path is proven stays in the queue until its routes, (optional) gate and choke
points are done; the survey never calls it complete, never publishes a total or a zero before they are, and everything resumes."""
import pytest

from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import resumable_search as rs
from test_auto_exhaustive import default_prescreen
from test_auto_exhaustive_continuous import PROFILE, TASK, pair, universe_of
from test_resumable_routes import merge_graph
from test_resumable_search import Crash

SMALL = {**PROFILE, 'ladder': [{'round': 1, 'max_states': 2, 'max_seconds': 60.0}]}


def survey(tmp_path, graph, actions, pairs, expansions=None, *, gate_context=None, profile=SMALL, factory_kw=None, **kw):
    factory = ex.default_search_factory(graph, actions, TASK, cancel_check=kw.get('cancel_check'), analysis=True, gate_context=gate_context,
                                        on_expand=(expansions.append if expansions is not None else None), **(factory_kw or {}))
    return ex.ExhaustiveSurvey(graph, actions, profile, universe=universe_of(pairs), gate=None, budgets={'max_states_per_pair': 1}, search_factory=factory,
                               prescreen_fn=default_prescreen, workdir=tmp_path, persist=True, batch_size=2, commit_every=1, **kw)


def pairs_of():
    return [pair(0, 'A', 'T'), pair(1, 'E', 'B1'), pair(2, 'A', 'C')]


def test_a_proven_path_is_not_a_complete_candidate_and_the_coverage_says_so(tmp_path):
    graph, actions, _, _ = merge_graph()
    snapshots = []
    result = survey(tmp_path, graph, actions, pairs_of(), on_progress=lambda r: snapshots.append(r['coverage'])).run()
    middle = [c for c in snapshots if c['path_proven'] > c['complete_reachable'] and c['analysis_in_progress'] > 0]
    assert middle, 'there must be moments when a path is proven but its analysis is still running'
    assert all(c['fully_surveyed'] is False and c['survey_state'] == 'running' for c in middle)
    cov = result['coverage']
    assert result['status'] == 'complete' and cov['fully_surveyed'] is True and cov['analysis_in_progress'] == 0
    assert cov['complete_unreachable'] == 1 and cov['complete_reachable'] == 2 and cov['path_proven'] == 2 and cov['analysis_complete'] == 3
    assert cov['subtasks']['reachability'] == 3 and cov['subtasks']['routes'] == 3 and cov['subtasks']['choke_points'] == 2


def test_the_row_of_a_pair_in_progress_has_a_proven_path_and_nulls_for_the_rest(tmp_path):
    graph, actions, _, _ = merge_graph()
    seen = {'n': 0}
    runner = survey(tmp_path, graph, actions, pairs_of()[:1], cancel_check=lambda: seen['n'] >= 3)
    factory = runner.search_factory

    def counting(*a, **k):
        engine = factory(*a, **k)
        original = engine.run_slice
        engine.run_slice = lambda *x, **y: (seen.__setitem__('n', seen['n'] + 1), original(*x, **y))[1]
        return engine
    runner.search_factory = counting
    result = runner.run()
    row = result['states']['0000']
    assert result['status'] == 'cancelled' and row['status'] == 'inconclusive'
    assert row['reachable'] is True and row['reachability_complete'] is True and row['candidate_analysis_complete'] is False
    assert row['choke_point_count'] is None and row['hard_choke_point_count'] is None and row['adaptive_gate_pass'] is None
    assert result['best'] is None and result['best_so_far_is_provisional'] is True
    assert result['coverage']['complete_reachable'] == 0 and result['coverage']['analysis_in_progress'] == 1


def test_the_best_so_far_only_ever_comes_from_a_candidate_whose_analysis_is_complete(tmp_path):
    graph, actions, _, _ = merge_graph()
    result = survey(tmp_path, graph, actions, pairs_of()).run()
    best = result['best']
    assert best is not None and best['candidate_analysis_complete'] is True and best['route_count'] >= 1 and best['choke_point_count'] is not None
    assert result['best_is_final'] is True


def test_a_cancel_and_a_resume_continue_every_subtask_without_repeating_search_work(tmp_path):
    graph, actions, _, _ = merge_graph()
    reference = []
    survey(tmp_path / 'whole', graph, actions, pairs_of(), reference).run()
    parts, seen = [], {'n': 0}
    first = survey(tmp_path / 'run', graph, actions, pairs_of(), parts, cancel_check=lambda: seen['n'] >= 5)
    original = first.search_factory

    def counting(*a, **k):
        engine = original(*a, **k)
        run_slice = engine.run_slice
        engine.run_slice = lambda *x, **y: (seen.__setitem__('n', seen['n'] + 1), run_slice(*x, **y))[1]
        return engine
    first.search_factory = counting
    cancelled = first.run()
    assert cancelled['status'] == 'cancelled' and cancelled['coverage']['fully_surveyed'] is False
    second = survey(tmp_path / 'run', graph, actions, pairs_of(), parts, resume_info={'mode': 'resumed'})
    done = second.run()
    assert done['status'] == 'complete' and done['coverage']['analysis_complete'] == 3
    assert sorted(parts) == sorted(reference), 'resuming expanded different states than one uninterrupted run'


def test_a_resource_error_stops_the_survey_resumable_with_every_claim_unknown(tmp_path):
    graph, actions, _, _ = merge_graph()
    result = survey(tmp_path, graph, actions, pairs_of(), factory_kw={'resources': {'free_bytes': lambda: 1}}).run()
    assert result['status'] == 'resource_error' and result['stop_reason'] == 'insufficient_disk' and result['resource_error']['resumable'] is True
    assert result['coverage']['complete_reachable'] == 0 and result['coverage']['complete_unreachable'] == 0 and result['best'] is None


def deep_pairs():
    return [pair(0, 'L0_0', 'L4_0', 3), pair(1, 'L0_0', 'L4_1', 3), pair(2, 'L0_0', 'L4_2', 3), pair(3, 'L0_0', 'T', 3), pair(4, 'L0_0', 'L1_0', 3)]


def test_the_shared_prepass_settles_unreachable_pairs_exactly_and_every_pair_keeps_a_record(tmp_path):
    from test_resumable_search import layered
    graph, actions, _, _ = layered(5, 3)
    plain_expanded, shared_expanded = [], []
    plain = survey(tmp_path / 'plain', graph, actions, deep_pairs(), plain_expanded, profile={**PROFILE, 'ladder': [{'round': 1, 'max_states': 50, 'max_seconds': 60.0}]}).run()
    fast = survey(tmp_path / 'fast', graph, actions, deep_pairs(), shared_expanded, profile={**PROFILE, 'ladder': [{'round': 1, 'max_states': 50, 'max_seconds': 60.0}]},
                  shared=True, shared_task=TASK).run()
    assert fast['status'] == plain['status'] == 'complete'
    assert {k: v['status'] for k, v in fast['states'].items()} == {k: v['status'] for k, v in plain['states'].items()}
    assert {k: v['reachable'] for k, v in fast['states'].items()} == {k: v['reachable'] for k, v in plain['states'].items()}
    assert fast['coverage']['shared_proofs'] == 4 and plain['coverage']['shared_proofs'] == 0
    assert all(fast['states'][d]['proof_reason'] == 'shared_entry_traversal_exhausted_within_horizon' for d in ('0000', '0001', '0002', '0003'))
    assert 'proof_reason' not in fast['states']['0004'] or fast['states']['0004'].get('proof_reason') is None
    assert len(fast['queue']) == 5 and fast['coverage']['exact_checked'] == 5 and fast['coverage']['not_evaluated'] == 0
    assert len(shared_expanded) < len(plain_expanded), (len(shared_expanded), len(plain_expanded))


def test_the_shared_prepass_never_touches_a_pair_it_cannot_prove_and_resumes_after_a_cancel(tmp_path):
    from test_resumable_search import layered
    graph, actions, _, _ = layered(5, 3)
    seen = {'n': 0}
    first = survey(tmp_path, graph, actions, deep_pairs(), shared=True, shared_task=TASK, cancel_check=lambda: seen['n'] >= 1)
    original = first._shared_prepass

    def once(*a, **k):
        seen['n'] += 1
        return original(*a, **k)
    first._shared_prepass = once
    stopped = first.run()
    assert stopped['status'] == 'cancelled' and stopped['coverage']['fully_surveyed'] is False
    resumed = survey(tmp_path, graph, actions, deep_pairs(), shared=True, shared_task=TASK, resume_info={'mode': 'resumed'}).run()
    assert resumed['status'] == 'complete' and resumed['coverage']['exact_checked'] == 5


def test_the_old_two_phase_semantics_are_unchanged_when_full_analysis_is_off(tmp_path):
    graph, actions, _, _ = merge_graph()
    factory = ex.default_search_factory(graph, actions, TASK)
    result = ex.ExhaustiveSurvey(graph, actions, SMALL, universe=universe_of(pairs_of()), gate=None, budgets={'max_states_per_pair': 1}, search_factory=factory,
                                 classify_fn=lambda p, o: {'route_count': 1, 'shared_branching_states': 0, 'adaptive_gate_pass': None,
                                                           'adaptive_gate_complete': None, 'adaptive_gate_reasons': [], 'classification_unfinished': False},
                                 prescreen_fn=default_prescreen, workdir=tmp_path, persist=True).run()
    assert result['coverage']['complete_reachable'] == 2 and result['coverage']['subtasks'] == {'reachability': 0, 'routes': 0, 'choke_points': 0, 'adaptive_gate': 0}
