"""GD8: the exhaustive Auto survey. Every candidate pair is examined (best first, none dropped), the retry ladder is bounded per attempt,
nothing unfinished becomes false/0/unreachable, and the whole run is durable: committed attempts are never repeated.
"""
import json
from pathlib import Path

import pytest

from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_retry_checkpoint import identity

ROOT = Path(__file__).resolve().parents[1]
DEEP, STANDARD = profiles.resolve('deep'), profiles.resolve('standard')
NOW = 1_800_000_000.0


class Crash(BaseException):
    """The process dying: nothing after it runs."""


def pair(i, scope=None):
    return {'digest': f'{i:04d}', 'entry': f'E{i % 3}', 'target': f'T{i}', 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8, 'target_scope': scope,
            'target_security_class': None, 'entry_assurance': 'no_known_privileged_signal', 'entry_name': f'e{i}', 'target_name': f't{i}'}


def universe(count, scopes=None):
    pairs = [pair(i, (scopes or {}).get(i)) for i in range(count)]
    return {'version': cu.UNIVERSE_VERSION, 'pairs': pairs, 'fingerprint': 'f' * 8 + str(count),
            'counts': {'pairs': count, 'entries_eligible': 3, 'targets_selectable': count}, 'pair_exclusions': {'entry_equals_target': 0},
            'excluded_entries': {}, 'excluded_targets': {}}


def default_prescreen(candidate):
    return {'prescreen_status': 'found', 'bounded_path_count': 1, 'shared_branching_actions': 0, 'shortest_path_length': 3,
            'dependency_slice_size': 4, 'topology_score': 5.0, 'lower_bound_distance': 3}


class Calls:
    def __init__(self, answers=None):
        self.answers, self.calls = answers or {}, []

    def __call__(self, graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None, limits=None):
        self.calls.append((candidate['digest'], limits['max_states'], remaining_seconds))
        answer = self.answers.get((candidate['digest'], limits['max_states'])) or self.answers.get(candidate['digest']) or 'unreachable'
        return row_for(candidate, answer)


def row_for(candidate, kind):
    base = {**candidate, 'search_status': 'complete_unreachable', 'ground_truth_status': 'complete', 'search_complete': True, 'reachable': False,
            'route_count': 0, 'choke_point_count': None, 'hard_choke_point_count': None, 'has_hard_choke_point': False,
            'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_reasons': [], 'choke_points_labelled': False,
            '_enumeration': {'big': 'object'}}
    if kind == 'unreachable':
        return base
    if kind == 'timeout':
        return {**base, 'search_status': 'inconclusive_timeout', 'ground_truth_status': 'inconclusive', 'search_complete': False, 'reachable': None,
                'budget_exhausted_stage': 'enumeration'}
    if kind == 'max_states':
        return {**base, 'search_status': 'inconclusive_max_states', 'ground_truth_status': 'inconclusive', 'search_complete': False, 'reachable': None,
                'budget_exhausted_stage': 'enumeration'}
    reach = {**base, 'search_status': 'complete_reachable', 'reachable': True, 'route_count': 2, 'shared_branching_states': 1}
    if kind == 'adaptive':
        return {**reach, 'adaptive_gate_pass': True, 'adaptive_gate_complete': True}
    if kind == 'non_adaptive':
        return {**reach, 'adaptive_gate_pass': False, 'adaptive_gate_complete': True}
    if kind == 'gate_cut':
        return {**reach, 'adaptive_gate_pass': None, 'adaptive_gate_complete': False, 'adaptive_gate_reasons': ['inconclusive_dp_timeout']}
    raise AssertionError(kind)


def survey(count=6, answers=None, profile=STANDARD, **kw):
    calls = Calls(answers)
    runner = ex.ExhaustiveSurvey(None, {}, profile, universe=universe(count, kw.pop('scopes', None)), gate=kw.pop('gate', None),
                                 budgets={'max_states_per_pair': 20000}, survey_fn=calls, prescreen_fn=kw.pop('prescreen_fn', default_prescreen),
                                 batch_size=kw.pop('batch_size', 2), commit_every=kw.pop('commit_every', 1), **kw)
    return runner, calls


# ------------------------------------------------------------------------------------- coverage of the whole set


def test_every_pair_is_examined_and_an_early_adaptive_hit_does_not_stop_the_survey():
    runner, calls = survey(7, {'0000': 'adaptive'})
    result = runner.run()
    assert sorted({d for d, _, _ in calls.calls}) == [f'{i:04d}' for i in range(7)]
    assert result['coverage']['exact_checked'] == 7 and result['coverage']['not_evaluated'] == 0
    assert result['stop_reason'] == 'queue_exhausted' and result['status'] == 'complete'


def test_a_queue_record_exists_for_every_pair_with_the_required_fields():
    result = survey(5)[0].run()
    assert len(result['queue']) == 5
    need = {'digest', 'entry', 'target', 'goal_mode', 'horizon', 'target_scope', 'candidate_class', 'structural_signals', 'priority_band',
            'priority_reasons', 'prescreen_status', 'current_round', 'state', 'terminal', 'exact_conclusion'}
    assert all(need <= set(record) for record in result['queue'])


def test_work_follows_the_waves_but_nothing_is_dropped():
    def screen(candidate):
        i = int(candidate['digest'])
        if i == 3:
            return {**default_prescreen(candidate), 'bounded_path_count': 2}                       # wave 1
        if i == 4:
            return {**default_prescreen(candidate), 'prescreen_status': 'unreachable', 'bounded_path_count': 0}  # wave 6
        return default_prescreen(candidate)
    runner, calls = survey(6, prescreen_fn=screen, scopes={1: 'tier0_sid'})
    result = runner.run()
    order = [d for d, _, _ in calls.calls]
    assert order[0] == '0003' and order[-1] == '0004' and order.index('0001') < order.index('0000')   # wave1, then scoped path, then unscoped, unreachable last
    assert sorted(order) == [f'{i:04d}' for i in range(6)]
    assert [r['priority_band'] for r in result['queue']][0] == 'wave1_path_and_branching'


def test_priority_only_orders_and_never_removes_a_weak_pair():
    def screen(candidate):
        return {'prescreen_status': 'skipped_deadline', 'bounded_path_count': 0, 'shared_branching_actions': 0, 'dependency_slice_size': 0,
                'topology_score': 0.0, 'lower_bound_distance': None}
    result = survey(4, prescreen_fn=screen)[0].run()
    assert result['coverage']['exact_checked'] == 4 and all(r['priority_band'] == 'wave5_weak_signal' for r in result['queue'])


# ------------------------------------------------------------------------------------- exact search and the ladder


def test_complete_unreachable_is_terminal_and_never_retried():
    runner, calls = survey(3, profile=DEEP)
    result = runner.run()
    assert len(calls.calls) == 3 and result['coverage']['complete_unreachable'] == 3
    assert all(r['state'] == 'complete_unreachable' and r['terminal'] for r in result['queue'])


def test_inconclusive_is_retried_up_the_ladder_and_a_later_round_can_complete_it():
    runner, calls = survey(2, {('0000', 20000): 'max_states', ('0000', 75000): 'timeout', ('0000', 150000): 'non_adaptive'}, profile=DEEP)
    result = runner.run()
    assert [(d, s) for d, s, _ in calls.calls if d == '0000'] == [('0000', 20000), ('0000', 75000), ('0000', 150000)]
    record = next(r for r in result['queue'] if r['digest'] == '0000')
    assert record['state'] == 'complete_reachable' and record['current_round'] == 3 and record['terminal']
    assert [r['round'] for r in result['rounds']] == [1, 2, 3]


def test_each_attempt_has_its_own_finite_budget_from_the_round():
    runner, calls = survey(1, {'0000': 'timeout'}, profile=DEEP)
    runner.run()
    assert [(s, secs) for _, s, secs in calls.calls] == [(20000, 16.0), (75000, 60.0), (150000, 180.0), (300000, 600.0)]


def test_ladder_exhausted_is_terminal_and_every_claim_stays_null():
    runner, calls = survey(2, {'0000': 'timeout'}, profile=DEEP)
    result = runner.run()
    assert len(calls.calls) == 4 + 1
    record = next(r for r in result['queue'] if r['digest'] == '0000')
    assert record['state'] == 'ladder_exhausted' and record['terminal'] is True
    assert record['exact_conclusion'] is None
    state = result['states']['0000']
    assert state['reachable'] is None and state['search_complete'] is False and state['adaptive_gate_pass'] is None
    assert state['choke_point_count'] is None and state['hard_choke_point_count'] is None
    assert result['coverage']['ladder_exhausted'] == 1 and result['best'] is None


def test_the_standard_profile_has_a_single_round_and_leaves_unfinished_pairs_as_ladder_exhausted():
    runner, calls = survey(2, {'0000': 'max_states'}, profile=STANDARD)
    result = runner.run()
    assert [c for c in calls.calls if c[0] == '0000'] == [('0000', 20000, 16.0)]
    assert result['states']['0000']['status'] == 'ladder_exhausted' and result['coverage']['inconclusive'] == 0


def test_a_reachable_pair_whose_gate_did_not_finish_is_retried_and_never_called_non_adaptive():
    runner, calls = survey(1, {('0000', 20000): 'gate_cut', ('0000', 75000): 'gate_cut', ('0000', 150000): 'gate_cut', ('0000', 300000): 'gate_cut'},
                           profile=DEEP, gate=lambda c: {})
    result = runner.run()
    assert len(calls.calls) == 4
    state = result['states']['0000']
    assert state['adaptive_gate_pass'] is None and state['status'] == 'ladder_exhausted' and state['reachable'] is True
    assert result['coverage']['adaptive_verified'] == 0 and result['coverage']['adaptive_not_eligible'] == 0


def test_the_exact_conclusion_is_recorded_only_when_the_search_completed():
    result = survey(3, {'0000': 'adaptive', '0001': 'non_adaptive', '0002': 'unreachable'})[0].run()
    by = {r['digest']: r['exact_conclusion'] for r in result['queue']}
    assert by['0000'] == 'reachable_adaptive' and by['0001'] == 'reachable_not_adaptive' and by['0002'] == 'unreachable'


# ------------------------------------------------------------------------------------- coverage language and best-so-far


def test_coverage_separates_universe_visited_exact_retry_and_selected_evidence():
    runner, _ = survey(6, {'0000': 'adaptive', '0001': 'non_adaptive', '0002': 'max_states', '0003': 'timeout'}, profile=DEEP)
    cov = runner.run()['coverage']
    assert cov['universe_pairs'] == 6 and cov['prescreened'] == 6 and cov['exact_checked'] == 6
    assert (cov['complete_reachable'], cov['complete_unreachable'], cov['ladder_exhausted'], cov['not_evaluated'], cov['pending']) == (2, 2, 2, 0, 0)
    assert cov['adaptive_verified'] == 1 and cov['adaptive_not_eligible'] == 1
    assert cov['retry_attempts'] == 6 and cov['running'] == 0 and cov['fully_surveyed'] is True
    assert cov['survey_state'] == 'complete_with_unconcluded'                  # all visited, some pairs still unconcluded


def test_fully_concluded_only_when_every_pair_has_a_conclusion():
    cov = survey(4, {'0000': 'adaptive', '0001': 'non_adaptive'})[0].run()['coverage']
    assert cov['survey_state'] == 'complete' and cov['fully_surveyed'] is True and cov['ladder_exhausted'] == 0


def test_a_survey_that_stopped_early_is_never_complete():
    seen = {'n': 0}

    def cancel():
        return seen['n'] >= 3
    runner, calls = survey(8, cancel_check=cancel)
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    result = runner.run()
    cov = result['coverage']
    assert result['status'] == 'cancelled' and cov['not_evaluated'] == 5 and cov['pending'] == 5
    assert cov['fully_surveyed'] is False and cov['survey_state'] == 'cancelled'


def test_the_best_result_is_provisional_until_the_whole_queue_is_done():
    seen = {'n': 0}
    runner, calls = survey(6, {'0000': 'adaptive'}, cancel_check=lambda: seen['n'] >= 2)
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    partial = runner.run()
    assert partial['best'] is not None and partial['best']['adaptive_gate_pass'] is True
    assert partial['best_is_final'] is False and partial['best_label'] == 'best_so_far'
    full = survey(6, {'0000': 'adaptive'})[0].run()
    assert full['best_is_final'] is True and full['best']['digest'] == '0000'


def test_the_best_prefers_adaptive_then_exact_non_adaptive_with_a_stable_tie_break():
    result = survey(5, {'0000': 'non_adaptive', '0001': 'adaptive', '0003': 'adaptive'})[0].run()
    assert result['best']['digest'] == '0001'                                  # equal rank: the smaller digest, never a name
    result = survey(4, {'0002': 'non_adaptive'})[0].run()
    assert result['best']['digest'] == '0002' and result['best']['adaptive_gate_pass'] is False


def test_no_result_is_produced_for_a_dropped_pair_even_when_the_universe_is_large():
    result = survey(60, {'0007': 'adaptive'}, batch_size=7)[0].run()
    assert result['coverage']['exact_checked'] == 60 and len(result['queue']) == 60


# ------------------------------------------------------------------------------------- durability


def stored(tmp_path, now=NOW, count=6, **kw):
    ident = {**identity(), 'selection_strategy': 'auto_exhaustive',
             'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'f' * 8 + str(count), 'pair_count': count}, **kw.pop('ident', {})}
    store = ck.CheckpointStore(tmp_path / 'checkpoint.json', ident, now=lambda: now)
    info = store.begin(workflow_deadline_seconds=None, selection_deadline_seconds=None)
    runner, calls = survey(count, store=store, workdir=tmp_path, resume_info=info, **kw)
    return runner, calls, store


def test_a_run_without_an_absolute_deadline_is_recorded_as_such(tmp_path):
    runner, _, store = stored(tmp_path)
    assert store.state['no_absolute_deadline'] is True and store.state['deadline_at'] is None
    assert store.remaining('workflow') == float('inf')
    state, problem = ck.read(tmp_path / 'checkpoint.json')
    assert problem is None and state['no_absolute_deadline'] is True


def test_a_cancel_between_two_batches_resumes_without_repeating_any_committed_attempt(tmp_path):
    seen = {'n': 0}
    runner, calls, store = stored(tmp_path, cancel_check=lambda: seen['n'] >= 2, batch_size=2)
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    first = runner.run()
    assert first['status'] == 'cancelled' and first['coverage']['exact_checked'] == 2
    done = {d for d, _, _ in calls.calls}
    runner2, calls2, _ = stored(tmp_path, now=NOW + 60)
    second = runner2.run()
    assert not ({d for d, _, _ in calls2.calls} & done), 'a committed attempt was run again'
    assert second['status'] == 'complete' and second['coverage']['exact_checked'] == 6 and second['resumed'] is True
    assert second['coverage']['reused_attempts'] == 2


def test_a_crash_in_the_middle_reruns_only_what_was_never_committed(tmp_path):
    seen = {'n': 0}

    def dying(*args, **kw):
        seen['n'] += 1
        if seen['n'] == 4:
            raise Crash()
        return Calls()(*args, **kw)
    runner, _, _ = stored(tmp_path, commit_every=1)
    runner.survey_fn = dying
    with pytest.raises(Crash):
        runner.run()
    runner2, calls2, _ = stored(tmp_path, now=NOW + 30, commit_every=1)
    result = runner2.run()
    assert len(calls2.calls) == 3 and result['coverage']['reused_attempts'] == 3 and result['coverage']['fully_surveyed'] is True


def test_attempts_that_were_buffered_but_not_flushed_are_rerun_from_scratch(tmp_path):
    seen = {'n': 0}

    def dying(*args, **kw):
        seen['n'] += 1
        if seen['n'] == 5:
            raise Crash()
        return Calls()(*args, **kw)
    runner, _, _ = stored(tmp_path, commit_every=3)
    runner.survey_fn = dying
    with pytest.raises(Crash):
        runner.run()
    runner2, calls2, _ = stored(tmp_path, now=NOW + 30, commit_every=3)
    result = runner2.run()
    assert result['coverage']['reused_attempts'] == 3 and len(calls2.calls) == 3          # attempts 4 was buffered and never committed


def test_progress_never_goes_backwards_across_a_resume(tmp_path):
    seen, fractions = {'n': 0}, []
    runner, _, _ = stored(tmp_path, cancel_check=lambda: seen['n'] >= 3, on_progress=lambda r: fractions.append(r['fraction']))
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    runner.run()
    runner2, _, _ = stored(tmp_path, now=NOW + 5, on_progress=lambda r: fractions.append(r['fraction']))
    runner2.run()
    assert fractions == sorted(fractions) and fractions[-1] == 1.0 and all(0 <= f <= 1 for f in fractions)


def test_a_fingerprint_mismatch_does_not_reuse_old_attempts(tmp_path):
    runner, _, _ = stored(tmp_path)
    runner.run()
    changed = {'candidate_universe': {'version': cu.UNIVERSE_VERSION, 'fingerprint': 'OTHER', 'pair_count': 6}}
    runner2, calls2, store2 = stored(tmp_path, now=NOW + 5, ident=changed)
    assert store2.info['mode'] == 'fresh_after_mismatch' and [m['field'] for m in store2.info['mismatches']] == ['candidate_universe']
    result = runner2.run()
    assert len(calls2.calls) == 6 and result['coverage']['reused_attempts'] == 0 and result['resumed'] is False


def test_the_strategy_is_part_of_the_checkpoint_identity_so_an_old_selector_never_resumes_silently(tmp_path):
    runner, _, _ = stored(tmp_path)
    runner.run()
    legacy = ck.CheckpointStore(tmp_path / 'checkpoint.json', identity(), now=lambda: NOW + 9)
    info = legacy.begin(workflow_deadline_seconds=14400.0, selection_deadline_seconds=10800.0)
    assert info['mode'] == 'fresh_after_mismatch' and {m['field'] for m in info['mismatches']} == {'selection_strategy', 'candidate_universe'}


def test_a_corrupt_attempt_segment_fails_closed(tmp_path):
    runner, _, _ = stored(tmp_path)
    runner.run()
    segment = sorted((tmp_path / 'attempts').glob('seg_*.json'))[0]
    segment.write_bytes(segment.read_bytes()[:20])
    runner2, _, _ = stored(tmp_path, now=NOW + 5)
    with pytest.raises(ck.CheckpointError) as raised:
        runner2.run()
    assert raised.value.code in ('unreadable', 'digest', 'schema')


def test_the_prescreen_is_reused_on_resume_and_a_changed_queue_order_fails_closed(tmp_path):
    runner, _, store = stored(tmp_path)
    runner.run()
    cache = tmp_path / 'prescreen_cache.json'
    assert cache.is_file() and not list(tmp_path.glob('*.tmp'))
    again = {'n': 0}

    def counting(candidate):
        again['n'] += 1
        return default_prescreen(candidate)
    runner2, _, _ = stored(tmp_path, now=NOW + 5, prescreen_fn=counting)
    runner2.run()
    assert again['n'] == 0
    body, _ = ck.read(cache)
    body['items']['0000']['bounded_path_count'] = 2                                      # a different queue order than the one recorded
    ck.atomic_write(cache, body)
    runner3, _, _ = stored(tmp_path, now=NOW + 9)
    with pytest.raises(ex.QueueOrderMismatch):
        runner3.run()


def test_the_heartbeat_announces_every_attempt_with_its_finite_budget():
    beats = []
    runner, _ = survey(3, {'0000': 'timeout'}, profile=DEEP, heartbeat=beats.append)
    runner.run()
    attempts = [b for b in beats if b['phase'] == 'attempt']
    assert len(attempts) == 3 + 3 and all(b['attempt_budget_seconds'] > 0 for b in attempts)
    assert {b['phase'] for b in beats} >= {'prescreen', 'attempt'}


def test_a_session_limit_pauses_at_a_checkpoint_and_is_not_completion(tmp_path):
    now = {'t': 0.0}

    def clock():
        now['t'] += 10.0
        return now['t']
    runner, _, _ = stored(tmp_path, clock=clock, session_seconds=35.0)
    result = runner.run()
    assert result['status'] == 'paused' and result['stop_reason'] == 'session_limit'
    assert result['coverage']['fully_surveyed'] is False and result['coverage']['survey_state'] == 'paused'
    state, _ = ck.read(tmp_path / 'checkpoint.json')
    assert state['extra']['stop_reason'] == 'session_limit' and state['extra']['status'] == 'paused'


def test_the_checkpoint_records_the_queue_hash_batch_pair_round_best_and_used_time(tmp_path):
    seen = {'n': 0}
    runner, _, _ = stored(tmp_path, cancel_check=lambda: seen['n'] >= 3, batch_size=2)
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    result = runner.run()
    extra = ck.read(tmp_path / 'checkpoint.json')[0]['extra']
    assert extra['order_sha256'] == result['order_sha256'] and extra['phase'] == 'survey' and extra['round'] == 1
    assert extra['batch'] >= 1 and extra['pair']['digest'] and extra['attempts_committed'] == 3
    assert extra['coverage']['exact_checked'] == 3 and 'used_seconds' in extra and extra['stop_reason'] == 'cancelled'


def test_the_survey_never_touches_a_learned_quantity():
    source = (ROOT / 'src/rladpath/experiment_v2/auto_exhaustive.py').read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', "get('name')", 'startswith('):
        assert word not in source, word
