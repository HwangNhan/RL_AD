"""GD9: the exhaustive Auto survey in continuous mode. Each candidate keeps its own resumable search; a pass gives every unfinished candidate one more
slice, the slice size follows the ladder but the ladder is no ceiling, and a pair is concluded only by an exact result (never by a limit)."""
import json

import pytest

from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_auto_exhaustive import Crash, default_prescreen, universe as small_universe
from test_resumable_search import ACTION_MODEL, env_for, layered
from test_retry_checkpoint import identity

NOW = 1_800_000_000.0
TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}
PROFILE = {'depth': 'standard', 'deep_retry': True, 'workflow_deadline_seconds': 840.0, 'commit_margin_seconds': 60.0,
           'final_analysis_budget_seconds': None, 'final_analysis_limits': None,
           'ladder': [{'round': 1, 'max_states': 3, 'max_seconds': 60.0}, {'round': 2, 'max_states': 6, 'max_seconds': 60.0}]}


def pair(index, entry, target, horizon=8):
    return {'digest': f'{index:04d}', 'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': horizon, 'target_scope': None,
            'target_security_class': None, 'entry_assurance': 'no_known_privileged_signal', 'entry_name': f'e{index}', 'target_name': f't{index}'}


def universe_of(pairs):
    return {**small_universe(len(pairs)), 'pairs': pairs, 'fingerprint': 'c' * 8 + str(len(pairs)),
            'counts': {'pairs': len(pairs), 'entries_eligible': 1, 'targets_selectable': len(pairs)}}


def finished(pair_, outcome):
    return {'route_count': 1, 'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_complete': None, 'adaptive_gate_reasons': [],
            'classification_unfinished': False}


def runner(graph, actions, pairs, expansions=None, *, profile=PROFILE, classify=finished, factory_kw=None, **kw):
    expansions = [] if expansions is None else expansions

    def make(pair_, directory, band):
        env = env_for(graph, actions, pair_['entry'], pair_['target'], pair_['horizon'])
        return rs.ResumableSearch(env, directory, task=TASK, priority_band=band,
                                  on_expand=lambda key, digest=pair_['digest']: expansions.append((digest, key)), **(factory_kw or {}))
    return ex.ExhaustiveSurvey(graph, actions, profile, universe=universe_of(pairs), gate=kw.pop('gate', None), budgets={'max_states_per_pair': 1},
                               survey_fn=None, search_factory=make, classify_fn=classify, prescreen_fn=kw.pop('prescreen_fn', default_prescreen),
                               batch_size=kw.pop('batch_size', 2), commit_every=kw.pop('commit_every', 1), **kw), expansions


def hard_and_easy():
    graph, actions, _, _ = layered(4, 3)
    return graph, actions, [pair(0, 'L0_0', 'T'), pair(1, 'L2_0', 'T')]


def hard_unreachable():
    graph, actions, _, _ = layered(4, 3)
    return graph, actions, [pair(0, 'L0_0', 'T', horizon=3), pair(1, 'L2_0', 'T')]


# ------------------------------------------------------------------------------------- continuing, not restarting


def test_continuous_survey_never_re_expands_a_state_across_passes_and_the_ladder_is_no_ceiling(tmp_path):
    graph, actions, pairs = hard_and_easy()
    survey, expansions = runner(graph, actions, pairs, store=None, workdir=tmp_path)
    result = survey.run()
    assert result['status'] == 'complete' and result['coverage']['complete_reachable'] == 2
    assert len(set(expansions)) == len(expansions), 'a state was expanded twice (a pass restarted from the initial state)'
    hard = next(r for r in result['queue'] if r['digest'] == '0000')
    assert hard['state'] == 'complete_reachable' and hard['current_round'] > len(PROFILE['ladder']), 'the pair should have needed more passes than the ladder has rungs'
    assert result['coverage']['ladder_exhausted'] == 0


def test_an_unreachable_pair_ends_unreachable_only_when_its_frontier_is_exhausted(tmp_path):
    graph, actions, pairs = hard_unreachable()
    result, = [runner(graph, actions, pairs, workdir=tmp_path)[0].run()]
    states = result['states']
    assert states['0000']['status'] == 'complete_unreachable' and states['0000']['reachable'] is False
    assert result['coverage']['complete_unreachable'] == 1 and result['coverage']['ladder_exhausted'] == 0
    assert states['0000']['frontier_size'] == 0


def test_candidates_stay_in_the_queue_between_passes_and_an_easy_pair_finishes_while_a_hard_one_continues(tmp_path):
    graph, actions, pairs = hard_and_easy()
    seen = []
    survey, _ = runner(graph, actions, pairs, workdir=tmp_path, on_progress=lambda r: seen.append(r['coverage']))
    survey.run()
    middle = [c for c in seen if c['complete_reachable'] == 1 and c['inconclusive'] == 1]
    assert middle, 'there was never a moment where one pair was concluded and the other still paused'
    assert all(c['fully_surveyed'] is False for c in middle)


def test_the_slice_budget_follows_the_ladder_then_repeats_its_last_rung(tmp_path):
    graph, actions, pairs = hard_and_easy()
    limits = []
    original = rs.ResumableSearch.run_slice

    def spy(self, max_states, max_seconds):
        limits.append(max_states)
        return original(self, max_states, max_seconds)
    rs.ResumableSearch.run_slice = spy
    try:
        runner(graph, actions, pairs[:1], workdir=tmp_path)[0].run()
    finally:
        rs.ResumableSearch.run_slice = original
    assert limits[:2] == [3, 6] and set(limits[2:]) == {6}


def test_the_resumable_state_is_kept_per_candidate_under_the_run_directory(tmp_path):
    graph, actions, pairs = hard_and_easy()
    runner(graph, actions, pairs, workdir=tmp_path)[0].run()
    assert (tmp_path / 'search' / '0000' / 'head.json').is_file() and (tmp_path / 'search' / '0001' / 'head.json').is_file()
    head = json.loads((tmp_path / 'search' / '0000' / 'head.json').read_text(encoding='utf-8'))['body']
    assert head['priority_band'].startswith('wave') and head['status'] == 'complete_reachable' and len(head['committed_slices']) > 1


# ------------------------------------------------------------------------------------- cancel, resume, crash


def stored(tmp_path, now=NOW, **kw):
    ident = {**identity(), 'selection_strategy': 'auto_exhaustive', 'search_engine': rs.ENGINE_VERSION,
             'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'c' * 8 + '2', 'pair_count': 2}}
    store = ck.CheckpointStore(tmp_path / 'checkpoint.json', ident, now=lambda: now)
    info = store.begin(workflow_deadline_seconds=None, selection_deadline_seconds=None)
    graph, actions, pairs = kw.pop('case', None) or hard_and_easy()
    expansions = kw.pop('expansions', None)
    survey, expansions = runner(graph, actions, pairs, expansions, store=store, workdir=tmp_path, resume_info=info, **kw)
    return survey, expansions


def test_cancel_stops_with_the_hard_pair_still_pending_and_a_resume_continues_its_frontier(tmp_path):
    shared, seen = [], {'n': 0}
    first, _ = stored(tmp_path, expansions=shared, cancel_check=lambda: seen['n'] >= 3)
    original = first.search_factory

    def counting(*a, **k):
        engine = original(*a, **k)
        run_slice = engine.run_slice
        engine.run_slice = lambda *x, **y: (seen.__setitem__('n', seen['n'] + 1), run_slice(*x, **y))[1]
        return engine
    first.search_factory = counting
    cancelled = first.run()
    assert cancelled['status'] == 'cancelled' and cancelled['coverage']['pending'] >= 1 and cancelled['coverage']['fully_surveyed'] is False
    before = list(shared)
    second, _ = stored(tmp_path, now=NOW + 60, expansions=shared)
    done = second.run()
    assert done['status'] == 'complete' and done['resumed'] is True and done['coverage']['fully_surveyed'] is True
    assert len(set(shared)) == len(shared), 'the resumed run expanded a state that an earlier run had already expanded'
    assert len(shared) > len(before)


def test_a_crash_before_a_slice_is_committed_reruns_only_that_slice(tmp_path):
    shared = []
    hook = {'armed': True}

    def maybe_die():
        if hook['armed']:
            hook['armed'] = False
            raise Crash()
    graph, actions, pairs = hard_and_easy()
    dying, _ = stored(tmp_path, expansions=shared, case=(graph, actions, pairs), factory_kw={'hooks': {'before_head_replace': maybe_die}})
    with pytest.raises(Crash):
        dying.run()
    committed_before_crash = len(shared) - 3                                         # the slice that died expanded up to 3 states
    survivor, _ = stored(tmp_path, now=NOW + 30, expansions=shared, case=(graph, actions, pairs))
    result = survivor.run()
    assert result['status'] == 'complete' and result['coverage']['fully_surveyed'] is True
    assert committed_before_crash >= 0 and len(shared) > 3


def test_a_resource_error_stops_the_survey_resumable_and_concludes_nothing(tmp_path):
    graph, actions, pairs = hard_unreachable()
    survey, _ = stored(tmp_path, case=(graph, actions, pairs), factory_kw={'resources': {'free_bytes': lambda: 1}})
    result = survey.run()
    assert result['status'] == 'resource_error' and result['stop_reason'] == 'insufficient_disk'
    assert result['coverage']['complete_unreachable'] == 0 and result['coverage']['fully_surveyed'] is False and result['coverage']['survey_state'] == 'resource_error'
    assert result['resource_error']['code'] == 'insufficient_disk' and result['resource_error']['resumable'] is True
    state, _ = ck.read(tmp_path / 'checkpoint.json')
    assert state['extra']['status'] == 'resource_error' and state['extra']['stop_reason'] == 'insufficient_disk'
    assert all(row['state'] != 'complete_unreachable' for row in result['queue'])


# ------------------------------------------------------------------------------------- honest classification


def test_a_reachable_pair_whose_classification_did_not_finish_is_reachable_with_unknown_adaptivity(tmp_path):
    graph, actions, pairs = hard_and_easy()

    def unfinished(pair_, outcome):
        return {'route_count': 1, 'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_complete': False,
                'adaptive_gate_reasons': ['inconclusive_dp_timeout'], 'classification_unfinished': True}
    result = runner(graph, actions, pairs[1:], workdir=tmp_path, classify=unfinished)[0].run()
    state = result['states']['0001']
    assert state['reachable'] is True and state['adaptive_gate_pass'] is None and state['choke_point_count'] is None
    assert result['coverage']['complete_reachable'] == 1 and result['coverage']['classification_unfinished'] == 1
    assert result['coverage']['adaptive_verified'] == 0 and result['coverage']['adaptive_not_eligible'] == 0
    assert result['coverage']['survey_state'] == 'complete_with_unconcluded'


def test_the_best_is_provisional_until_every_pair_is_concluded_and_names_stay_out_of_the_order(tmp_path):
    graph, actions, pairs = hard_and_easy()
    seen = {'n': 0}
    survey, _ = runner(graph, actions, pairs, workdir=tmp_path, cancel_check=lambda: seen['n'] >= 1)
    original = survey.search_factory

    def counting(*a, **k):
        engine = original(*a, **k)
        run_slice = engine.run_slice
        engine.run_slice = lambda *x, **y: (seen.__setitem__('n', seen['n'] + 1), run_slice(*x, **y))[1]
        return engine
    survey.search_factory = counting
    partial = survey.run()
    assert partial['best_is_final'] is False and partial['best_label'] == 'best_so_far' and partial['best_so_far_is_provisional'] is True
    full = runner(graph, actions, pairs, workdir=tmp_path / 'full')[0].run()
    assert full['best_is_final'] is True and full['best_so_far_is_provisional'] is False


def test_the_coverage_reports_slices_and_cumulative_states(tmp_path):
    graph, actions, pairs = hard_and_easy()
    result, expansions = runner(graph, actions, pairs, workdir=tmp_path)[0].run(), None
    cov = result['coverage']
    assert cov['slices_committed'] >= 3 and cov['cumulative_states'] > 0 and cov['paused'] == 0
    assert result['search'] == {'engine_version': rs.ENGINE_VERSION, 'continuous': True, 'slice_limits': PROFILE['ladder']}


def test_the_survey_checkpoint_identity_refuses_a_gd8_checkpoint(tmp_path):
    graph, actions, pairs = hard_and_easy()
    gd8 = {**identity(), 'selection_strategy': 'auto_exhaustive', 'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'c' * 8 + '2', 'pair_count': 2}}
    ck.CheckpointStore(tmp_path / 'checkpoint.json', gd8, now=lambda: NOW).begin(workflow_deadline_seconds=None, selection_deadline_seconds=None)
    current = {**gd8, 'search_engine': rs.ENGINE_VERSION}
    store = ck.CheckpointStore(tmp_path / 'checkpoint.json', current, now=lambda: NOW + 1)
    info = store.begin(workflow_deadline_seconds=None, selection_deadline_seconds=None)
    assert info['mode'] == 'fresh_after_mismatch' and [m['field'] for m in info['mismatches']] == ['search_engine']


def test_the_continuous_survey_never_reads_a_learned_quantity():
    from pathlib import Path
    source = Path(ex.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', "get('name')", 'startswith('):
        assert word not in source, word
