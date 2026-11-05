"""GD3: the deep retry ladder. Standard stays untouched; deep passes explicit limits and records them."""
import json

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import candidate_classes as classes
from rladpath.experiment_v2 import deep_retry
from test_auto_selector_ranking import BACKUP, DA, two_target_graph
from test_selector_v3 import split_gate

DEEP = profiles.resolve('deep')


def base_row(digest, **kw):
    row = {'entry': 'E', 'target': digest, 'entry_name': 'e', 'target_name': digest, 'goal_mode': 'OBJECT_CONTROL',
           'horizon': 8, 'digest': digest, 'target_security_class': 'tier0_group', 'entry_security_class': 'low',
           'target_class_group': 'tier0', 'topology_score': 1.0, 'search_status': 'inconclusive_max_states',
           'ground_truth_status': 'inconclusive', 'search_complete': False, 'reachable': None, 'route_count': 0,
           'choke_point_count': None, 'hard_choke_point_count': None, 'has_hard_choke_point': False,
           'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_reasons': [],
           'budget_exhausted_stage': 'enumeration', 'bounded_path_count': 3, 'shared_branching_actions': 2}
    return {**row, **kw}


def complete(row, gate=False, **kw):
    return {**row, 'search_status': 'complete_reachable', 'ground_truth_status': 'complete', 'search_complete': True,
            'reachable': True, 'route_count': 2, 'adaptive_gate_pass': gate, 'adaptive_gate_complete': True,
            'budget_exhausted_stage': None, **kw}


class Recorder:
    """A stand-in for `survey` that answers by round, so no real search is needed."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None, limits=None):
        self.calls.append({'digest': candidate['digest'], 'limits': dict(limits), 'remaining': remaining_seconds,
                           'carried': sorted(k for k in candidate if k.startswith('_'))})
        return self.answers(candidate, limits)


def runner_for(survey_fn, **kw):
    clock = kw.pop('clock', None) or (lambda: 0.0)
    return deep_retry.DeepRetryRunner(None, {}, DEEP, gate=None, budgets=dict(sel.DEFAULT_BUDGETS), deadline=kw.pop('deadline', 1e9),
                                      clock=clock, survey_fn=survey_fn, **kw)


def by_round(limit_to_result):
    def answer(candidate, limits):
        return limit_to_result[limits['max_states']](candidate)
    return answer


# ------------------------------------------------------------------------------------- explicit limits


def test_survey_with_explicit_limits_does_not_use_the_module_default_cap(monkeypatch):
    graph, actions = two_target_graph()
    candidate = sel.structural_shortlist(graph, actions)[0][0]
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {'max_states': 1, 'max_seconds': 30.0, 'max_raw_paths': 1})
    starved = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS)
    assert starved['search_complete'] is False                       # the standard path is still capped
    explicit = profiles.limits_of(DEEP['ladder'][1])
    deep = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS, limits=explicit)
    assert deep['search_complete'] is True
    assert deep['_limits'] == explicit                               # recorded, not inferred
    assert gt.DEFAULT_LIMITS == {'max_states': 1, 'max_seconds': 30.0, 'max_raw_paths': 1}


def test_explicit_limits_are_still_shortened_by_what_the_selector_has_left():
    graph, actions = two_target_graph()
    candidate = sel.structural_shortlist(graph, actions)[0][0]
    row = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS, remaining_seconds=2.0,
                     limits=profiles.limits_of(DEEP['ladder'][3]))
    assert row['_limits']['max_seconds'] <= 2.0 and row['_limits']['max_states'] == 300000


def test_label_choke_points_accepts_explicit_limits():
    graph, actions = two_target_graph()
    candidate = sel.structural_shortlist(graph, actions)[0][0]
    row = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS)
    labelled = sel.label_choke_points(graph, actions, row, budgets=sel.DEFAULT_BUDGETS,
                                      limits=profiles.limits_of(DEEP['ladder'][2]))
    assert labelled['_limits']['max_states'] == 150000 and labelled['_limits']['max_raw_paths'] == 150000


def test_the_standard_search_limits_are_unchanged_without_explicit_limits():
    assert sel._limits(sel.DEFAULT_BUDGETS) == {'max_states': 20000, 'max_seconds': 8.0}


# ------------------------------------------------------------------------------------- rounds


def test_max_states_in_round_one_resolves_in_round_two():
    seen = Recorder(by_round({75000: lambda c: complete(c)}))
    runner = runner_for(seen)
    out = runner([base_row('a')])
    assert [c['limits']['max_states'] for c in seen.calls] == [75000]
    assert out[0]['search_complete'] is True and out[0]['adaptive_gate_pass'] is False
    report = runner.report
    assert report['profile'] == 'deep' and report['stop_reason'] == 'all_resolved'
    assert [r['round'] for r in report['rounds']] == [2]
    assert report['rounds'][0]['limits'] == profiles.limits_of(DEEP['ladder'][1])
    assert report['rounds'][0]['resolved'] == 1


def test_a_timeout_in_round_one_can_be_completed_in_a_later_round():
    seen = Recorder(by_round({75000: lambda c: {**c, 'search_status': 'inconclusive_timeout'},
                              150000: lambda c: complete(c, gate=True)}))
    runner = runner_for(seen)
    out = runner([base_row('a', search_status='inconclusive_timeout')])
    assert [c['limits']['max_states'] for c in seen.calls] == [75000, 150000]
    assert out[0]['adaptive_gate_pass'] is True
    assert [r['round'] for r in runner.report['rounds']] == [2, 3]


def test_an_unresolved_candidate_stays_unknown_after_the_whole_ladder():
    seen = Recorder(lambda c, limits: {**c, 'search_status': 'inconclusive_timeout'})
    runner = runner_for(seen)
    out = runner([base_row('a')])
    assert [c['limits']['max_states'] for c in seen.calls] == [75000, 150000, 300000]
    assert out[0]['search_complete'] is False and out[0]['reachable'] is None     # never false / unreachable
    assert runner.report['stop_reason'] == 'ladder_exhausted' and runner.report['completed_ladder'] is True
    assert runner.report['rounds'][-1]['still_inconclusive'] == 1


def test_gate_inconclusive_is_retried_but_a_completed_negative_is_not():
    cut = complete(base_row('cut'), gate=None, adaptive_gate_complete=False, adaptive_gate_reasons=['inconclusive_dp_timeout'])
    done = complete(base_row('done'), gate=False)
    seen = Recorder(lambda c, limits: complete(c, gate=False))
    out = runner_for(seen)([cut, done])
    assert {c['digest'] for c in seen.calls} == {'cut'}
    assert {r['digest']: r for r in out}['done'] == done                              # untouched


def test_a_candidate_that_failed_replay_is_not_a_budget_problem_and_is_not_retried():
    broken = base_row('x', search_status='replay_failed')
    seen = Recorder(lambda c, limits: complete(c))
    runner_for(seen)([broken])
    assert seen.calls == []


def test_an_adaptive_verified_result_stops_the_ladder_early():
    seen = Recorder(lambda c, limits: complete(c, gate=True) if c['digest'] == 'a' else {**c})
    runner = runner_for(seen)
    runner([base_row('a'), base_row('b')])
    assert [c['digest'] for c in seen.calls] == ['a']
    assert runner.report['stop_reason'] == 'adaptive_verified'


def test_no_stale_private_state_is_carried_into_a_retry():
    stale = base_row('a', _enumeration={'status': 'inconclusive_max_states'}, _audit={'old': 1}, _timing={'t': 1})
    seen = Recorder(lambda c, limits: complete(c))
    runner_for(seen)([stale])
    assert seen.calls[0]['carried'] == []


def test_one_candidate_cannot_consume_the_whole_budget():
    seen = Recorder(lambda c, limits: {**c, 'search_status': 'inconclusive_timeout'})
    runner_for(seen)([base_row('a'), base_row('b')])
    for call in seen.calls:
        cap = 2 * call['limits']['max_seconds']
        assert call['remaining'] <= cap + 1e-9
    assert {c['digest'] for c in seen.calls} == {'a', 'b'}


def test_candidates_are_retried_in_queue_order_each_round():
    seen = Recorder(lambda c, limits: {**c, 'search_status': 'inconclusive_timeout'})
    runner_for(seen)([base_row('a'), base_row('b')])
    assert [c['digest'] for c in seen.calls[:2]] == [c['digest'] for c in seen.calls[2:4]]


# ------------------------------------------------------------------------------------- deadline and cancel


def test_when_the_deadline_passes_remaining_candidates_stay_unknown_and_nothing_more_runs():
    now = {'t': 0.0}

    def survey_fn(graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None, limits=None):
        now['t'] += 50.0
        return {**candidate, 'search_status': 'inconclusive_timeout'}
    runner = runner_for(survey_fn, clock=lambda: now['t'], deadline=60.0)
    out = runner([base_row('a'), base_row('b')])
    assert now['t'] == 100.0                                                       # a ran, b ran, then the deadline hit
    assert runner.report['stop_reason'] == 'deadline' and runner.report['completed_ladder'] is False
    assert all(row['search_complete'] is False and row['reachable'] is None for row in out)


def test_a_cancel_request_stops_before_the_next_candidate():
    calls = []
    cancelled = {'v': False}

    def survey_fn(graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None, limits=None):
        calls.append(candidate['digest'])
        cancelled['v'] = True
        return {**candidate, 'search_status': 'inconclusive_timeout'}
    runner = runner_for(survey_fn, cancel_check=lambda: cancelled['v'])
    runner([base_row('a'), base_row('b')])
    assert calls == ['a'] and runner.report['stop_reason'] == 'cancelled'
    assert runner.report['cancelled'] is True


def test_progress_is_reported_after_every_candidate():
    ticks = []
    seen = Recorder(lambda c, limits: {**c, 'search_status': 'inconclusive_timeout'})
    runner_for(seen, on_progress=lambda report: ticks.append(json.dumps(report)))([base_row('a'), base_row('b')])
    assert len(ticks) >= len(seen.calls)
    assert json.loads(ticks[-1])['profile'] == 'deep'


def test_running_the_ladder_never_mutates_the_module_default_limits():
    before = dict(gt.DEFAULT_LIMITS)
    runner_for(Recorder(lambda c, limits: complete(c)))([base_row('a')])
    assert gt.DEFAULT_LIMITS == before


def test_the_standard_profile_has_nothing_to_retry():
    runner = deep_retry.DeepRetryRunner(None, {}, profiles.resolve('standard'), gate=None,
                                        budgets=dict(sel.DEFAULT_BUDGETS), deadline=1e9, clock=lambda: 0.0,
                                        survey_fn=Recorder(lambda c, limits: complete(c)))
    out = runner([base_row('a')])
    assert out[0]['search_complete'] is False and runner.report['stop_reason'] == 'not_retry_capable'


# ------------------------------------------------------------------------------------- selector integration


def test_the_selector_records_the_profile_and_the_rounds_and_skips_its_own_labelling_after_a_retry():
    graph, actions = two_target_graph()

    class Fake:
        report = {'profile': 'deep', 'rounds': [{'round': 2}], 'stop_reason': 'all_resolved', 'completed_ladder': True}

        def __call__(self, rows):
            return [{**r, 'adaptive_gate_pass': True, 'adaptive_gate_complete': True, 'adaptive_gate_reasons': []}
                    for r in rows]
    task, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}), retry_capable=True,
                                    retry_runner=Fake(), analysis_profile=DEEP)
    assert receipt['analysis_profile']['depth'] == 'deep'
    assert receipt['analysis_profile']['ladder'][1]['max_states'] == 75000
    assert receipt['retry_rounds'] == Fake.report
    assert receipt['retry_policy'] == {'retry_capable': True, 'profile': 'deep', 'deep_execution': True}
    assert receipt['labelling_deferred_to_final_analysis'] is True
    assert task['target'] == BACKUP and task.get('choke_points_labelled') is False
    json.dumps(receipt)


def test_the_standard_receipt_names_the_standard_profile_and_defers_nothing():
    graph, actions = two_target_graph()
    _, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}))
    assert receipt['analysis_profile']['depth'] == 'standard' and receipt['analysis_profile']['deep_retry'] is False
    assert receipt['retry_rounds'] is None and receipt['labelling_deferred_to_final_analysis'] is False
    assert receipt['retry_policy']['deep_execution'] is False


def test_selection_stays_provisional_when_the_runner_ran_out_of_time_with_potential_pending():
    graph, actions = two_target_graph()

    class Stopped:
        report = {'profile': 'deep', 'rounds': [], 'stop_reason': 'deadline', 'completed_ladder': False}

        def __call__(self, rows):
            return rows
    task, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}), retry_capable=True,
                                    retry_runner=Stopped(), analysis_profile=DEEP)
    assert task is not None and receipt['selection_final'] is False
    assert receipt['stop_reason'] == 'pending_adaptive_potential_retry'


def test_selection_is_final_when_the_whole_ladder_was_tried_even_if_potential_remains():
    graph, actions = two_target_graph()

    class Exhausted:
        report = {'profile': 'deep', 'rounds': [{'round': 2}], 'stop_reason': 'ladder_exhausted', 'completed_ladder': True}

        def __call__(self, rows):
            return rows
    _, receipt = sel.select_task(graph, actions, gate=split_gate({DA}, {BACKUP}), retry_capable=True,
                                 retry_runner=Exhausted(), analysis_profile=DEEP)
    assert receipt['selection_final'] is True and receipt['retry_pending_count'] >= 1


def test_the_retry_stage_is_not_tied_to_the_standard_tier_b_deadline():
    graph, actions = two_target_graph()
    ran = []

    def runner(rows):
        ran.append(len(rows))
        return rows
    runner.report = {'profile': 'deep', 'rounds': [], 'stop_reason': 'all_resolved', 'completed_ladder': True}
    now = {'t': 0.0, 'gates': 0}
    inner = split_gate({DA}, {BACKUP})

    def gate(candidate, deadline=None, enumeration=None):
        now['gates'] += 1
        if now['gates'] == 2:                                                # after the last survey the Tier-B
            now['t'] += 10_000.0                                             # deadline is long gone
        return inner(candidate)
    sel.select_task(graph, actions, gate=gate, retry_capable=True, retry_runner=runner,
                    analysis_profile=DEEP, clock=lambda: now['t'])
    assert ran == [1]


# ------------------------------------------------------------------------------------- final analysis limits


def test_analyze_passes_explicit_limits_to_its_own_searches(monkeypatch):
    from test_v22_unified import request, small_chain
    from rladpath.experiment_v2 import unified_v22 as u
    graph, actions = small_chain()
    seen = {}
    real_enum, real_label = gt.enumerate_minimal_paths, gt.label_task

    def enum(env, limits=None, use_slice=True, deadline=None):
        seen.setdefault('enumerate', dict(limits or {}))
        return real_enum(env, limits, use_slice, deadline)

    def label(env, **kw):
        seen.setdefault('label', {k: kw.get(k) for k in ('max_states', 'max_seconds', 'max_raw_paths')})
        return real_label(env, **kw)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', enum)
    monkeypatch.setattr(gt, 'label_task', label)
    limits = DEEP['final_analysis_limits']
    u.analyze(request(), graph, actions, {'dataset_id': 'fixture'}, limits=limits)
    assert seen['enumerate']['max_states'] == 300000 and seen['label']['max_raw_paths'] == 300000


def test_analyze_without_limits_is_unchanged(monkeypatch):
    from test_v22_unified import request, small_chain
    from rladpath.experiment_v2 import unified_v22 as u
    graph, actions = small_chain()
    seen = {}
    real_enum = gt.enumerate_minimal_paths

    def enum(env, limits=None, use_slice=True, deadline=None):
        seen.setdefault('limits', limits)
        return real_enum(env, limits, use_slice, deadline)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', enum)
    u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    assert seen['limits'] is None
