"""Phase 1 (correctness-first deadline): the selector's per-pair and total budgets bound the whole exact work.

Before this fix `survey` passed only `max_seconds` to `enumerate_minimal_paths`. That bounds the raw search only;
canonicalisation and the subsequence-minimality replay ran unbounded (observed: 133 s and 294 s on a nominal 8 s
pair), so the 360 s selector deadline was overrun. The callee already accepts an absolute perf_counter deadline
(amendment A1_reliability_v1); these tests pin that the selector hands it down and never re-grants budget.
"""
from time import perf_counter

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from test_auto_selector_stratified import crowded_graph
from test_gate_tristate import make_gate

BUDGETS = sel.DEFAULT_BUDGETS


def adaptive_case():
    fx = alert_switch()
    return fx['graph'], fx['actions'], {'entry': fx['entry'], 'target': fx['target'],
                                        'goal_mode': 'OBJECT_CONTROL', 'horizon': fx['horizon']}


def spy_enumeration(monkeypatch):
    calls, real = [], gt.enumerate_minimal_paths

    def spy(env, limits=None, use_slice=True, deadline=None):
        calls.append({'limits': dict(limits or {}), 'deadline': deadline, 'at': perf_counter()})
        return real(env, limits, use_slice=use_slice, deadline=deadline)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', spy)
    return calls


class JumpingClock:
    """gt's module clock (used by the deadline checks): real time for the first `real_calls` reads, then far in
    the future. `_raw_paths` keeps its own default clock, so the raw search itself is never affected."""

    def __init__(self, real_calls):
        self.real_calls, self.calls = real_calls, 0

    def __call__(self):
        self.calls += 1
        return perf_counter() + (0.0 if self.calls <= self.real_calls else 10_000.0)


# ------------------------------------------------------------------------------- the deadline reaches the callee


def test_survey_hands_an_absolute_deadline_to_enumeration(monkeypatch):
    graph, actions, candidate = adaptive_case()
    calls = spy_enumeration(monkeypatch)
    before = perf_counter()
    sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=100.0)
    assert calls, 'survey did not enumerate'
    deadline = calls[0]['deadline']
    assert deadline is not None, 'survey must bound canonicalisation/minimality with an absolute deadline'
    assert before < deadline <= perf_counter() + BUDGETS['max_seconds_per_pair'] + 0.5


def test_the_pair_deadline_never_exceeds_the_selector_deadline(monkeypatch):
    graph, actions, candidate = adaptive_case()
    calls = spy_enumeration(monkeypatch)
    start = perf_counter()
    sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=2.0)
    assert calls[0]['deadline'] <= start + 2.0 + 0.5, 'the pair may not outlive what the selector has left'


def test_time_used_by_enumeration_is_not_re_granted_to_the_gate(monkeypatch):
    graph, actions, candidate = adaptive_case()
    seen = {}

    def gate(cand, deadline=None, enumeration=None):
        seen['deadline'] = deadline
        return {'pass': False, 'reasons': ['x']}
    real = gt.enumerate_minimal_paths

    def slow(env, limits=None, use_slice=True, deadline=None):
        result = real(env, limits, use_slice=use_slice, deadline=deadline)
        monkeypatch.setattr(sel, 'perf_counter', lambda: perf_counter() + 3.0)  # 3 s "spent" enumerating
        return result
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', slow)
    sel.survey(graph, actions, candidate, budgets=BUDGETS, gate=gate, remaining_seconds=10.0)
    assert seen['deadline'] <= 10.0 - 3.0 + 0.5


# ------------------------------------------------------------------------------- what the deadline must cover


def test_a_deadline_hit_in_canonicalisation_is_inconclusive_not_complete(monkeypatch):
    graph, actions, candidate = adaptive_case()
    clock = JumpingClock(real_calls=1)  # 1: enumerate_minimal_paths' own limit; then the first canonical check expires
    monkeypatch.setattr(gt, 'perf_counter', clock)
    row = sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=100.0)
    assert row['search_status'] == 'inconclusive_timeout'
    assert row['search_complete'] is False and row['reachable'] is None
    assert row['ground_truth_status'] == 'inconclusive'
    assert row['route_count'] == 0, 'a partial route count must never look like an exact one'
    assert row['_enumeration'].get('timed_out_in') == 'canonicalisation'


def test_a_deadline_hit_inside_the_minimality_replay_is_inconclusive(monkeypatch):
    graph, actions, candidate = adaptive_case()
    clock = JumpingClock(real_calls=2)  # the first canonical check passes; the minimality loop then expires
    monkeypatch.setattr(gt, 'perf_counter', clock)
    row = sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=100.0)
    assert clock.calls >= 3, 'the minimality loop was never reached'
    assert row['search_status'] == 'inconclusive_timeout' and row['search_complete'] is False


def test_an_inconclusive_survey_is_not_handed_to_the_gate_as_a_negative(monkeypatch):
    graph, actions, candidate = adaptive_case()
    monkeypatch.setattr(gt, 'perf_counter', JumpingClock(real_calls=1))
    row = sel.survey(graph, actions, candidate, budgets=BUDGETS, gate=make_gate(graph, actions),
                     remaining_seconds=100.0)
    assert row['adaptive_gate_pass'] is None, 'an unfinished search is unknown, never gate=False'


def test_counterfactual_labelling_is_bounded_by_the_selector_deadline(monkeypatch):
    graph, actions, candidate = adaptive_case()
    surveyed = sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=100.0)
    seen, real = {}, gt.label_task

    def spy(env, *args, **kwargs):
        seen.update(kwargs)
        return real(env, *args, **kwargs)
    monkeypatch.setattr(gt, 'label_task', spy)
    start = perf_counter()
    sel.label_choke_points(graph, actions, surveyed, budgets=BUDGETS, remaining_seconds=5.0)
    assert seen.get('deadline') is not None, 'labelling must share the selector deadline'
    assert seen['deadline'] <= start + 5.0 + 0.5


def test_labelling_that_runs_out_of_time_is_inconclusive_never_complete(monkeypatch):
    graph, actions, candidate = adaptive_case()
    surveyed = sel.survey(graph, actions, candidate, budgets=BUDGETS, remaining_seconds=100.0)
    monkeypatch.setattr(gt, 'perf_counter', JumpingClock(real_calls=1))
    labelled = sel.label_choke_points(graph, actions, surveyed, budgets=BUDGETS, remaining_seconds=100.0)
    assert labelled['ground_truth_status'] == 'inconclusive'
    assert labelled['search_complete'] is False
    assert not labelled['has_hard_choke_point'], 'no hard choke point from an unfinished counterfactual'


# ------------------------------------------------------------------------------- selector behaviour


def test_a_timed_out_first_candidate_does_not_stop_the_next_ones(monkeypatch):
    graph, actions = crowded_graph()
    real, calls = gt.enumerate_minimal_paths, {'n': 0}

    def first_times_out(env, limits=None, use_slice=True, deadline=None):
        calls['n'] += 1
        if calls['n'] == 1:
            return {'status': 'inconclusive_timeout', 'paths': [], 'dependencies': {}, 'counters': {},
                    'slice_action_count': 0, 'timed_out_in': 'canonicalisation'}
        return real(env, limits, use_slice=use_slice, deadline=deadline)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', first_times_out)
    task, receipt = sel.select_task(graph, actions)
    first = receipt['considered_pairs'][0]
    assert first['search_status'] == 'inconclusive_timeout' and first['adaptive_gate_pass'] is None
    assert receipt['candidate_pairs_considered'] > 1, 'later candidates must still be surveyed'


def test_an_exhausted_selector_starts_no_new_heavy_work_and_reports_unvisited(monkeypatch):
    graph, actions = crowded_graph()
    calls = spy_enumeration(monkeypatch)
    ticks = {'n': 0}

    def clock():
        # prescreen and the first survey see real time; afterwards the selector's deadline has passed
        ticks['n'] += 1
        return perf_counter() + (0.0 if calls == [] else 10_000.0)
    task, receipt = sel.select_task(graph, actions, clock=clock)
    assert receipt['candidate_pairs_considered'] == 1
    assert len(calls) == 1, 'no enumeration may start after the deadline'
    assert receipt['stop_reason'] == 'max_total_seconds'
    assert receipt['unvisited_pairs'] == receipt['shortlisted_pairs'] - 1


# ------------------------------------------------------------------------------- unchanged semantics


def test_a_wide_budget_gives_the_same_routes_dependencies_and_verdicts():
    graph, actions, candidate = adaptive_case()
    row = sel.survey(graph, actions, candidate, budgets=BUDGETS, gate=make_gate(graph, actions),
                     remaining_seconds=300.0)
    from rladpath.env.attack_path_env import AttackPathEnv
    env = AttackPathEnv(graph, actions, candidate['entry'], candidate['target'], candidate['horizon'],
                        candidate['goal_mode'], action_model_version=sel.ACTION_MODEL_VERSION)
    reference = gt.enumerate_minimal_paths(env, {'max_states': BUDGETS['max_states_per_pair'],
                                                 'max_seconds': 300.0}, use_slice=True)
    assert row['search_status'] == reference['status'] == 'complete_reachable'
    assert [p['actions'] for p in row['_enumeration']['paths']] == [p['actions'] for p in reference['paths']]
    assert ([p['dependency_steps'] for p in row['_enumeration']['paths']]
            == [p['dependency_steps'] for p in reference['paths']])
    assert row['route_count'] == len(reference['paths'])
    unbounded_gate = make_gate(graph, actions)(candidate)
    assert row['adaptive_gate_pass'] == unbounded_gate['pass']

    labelled = sel.label_choke_points(graph, actions, row, budgets=BUDGETS, remaining_seconds=300.0)
    plain = gt.label_task(env, max_states=BUDGETS['max_states_per_pair'], max_seconds=300.0, use_slice=True)
    assert labelled['ground_truth_status'] == plain['ground_truth_status'] == 'complete'
    assert ([(c['identity']['key'], c['label'], c['coverage']) for c in labelled['_label']['candidates']]
            == [(c['identity']['key'], c['label'], c['coverage']) for c in plain['candidates']])


def test_budget_values_and_ranking_are_unchanged():
    assert BUDGETS['max_seconds_per_pair'] == 8.0 and BUDGETS['max_total_seconds'] == 360.0
    assert BUDGETS['prescreen_seconds'] == 90.0 and BUDGETS['verification_seconds'] == 300.0
    assert sel.RANK_COMPONENTS == ('search_complete', 'reachable', 'adaptive_gate_pass', 'has_hard_choke_point',
                                   'route_count', 'shared_branching_states', 'target_security_class')
