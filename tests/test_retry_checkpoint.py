"""GD4: durable retry checkpoints. Atomic, versioned, fingerprinted; resume reruns only what never committed."""
import copy
import json
import os

import pytest

from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import deep_retry
from rladpath.experiment_v2 import retry_checkpoint as ck
from test_deep_retry import Recorder, base_row, complete

DEEP = profiles.resolve('deep')
NOW = 1_800_000_000.0


def identity(**kw):
    base = {'dataset_id': 'UP_1', 'config_identity': 'cfg-sha', 'graph_fingerprint': 'g1', 'catalog_fingerprint': 'c1',
            'parser_version': 'sharphound-loader-v2', 'action_model_version': 'a3-capabilities-v2',
            'selector_version': sel.SELECTOR_VERSION, 'contract_version': 'RL_ADPATH_V2_2_UNIFIED',
            'analysis_profile': 'deep', 'ladder': DEEP['ladder'], 'limits': {'final': DEEP['final_analysis_limits']},
            'source_zip_sha256': 'ab' * 32}
    return {**base, **kw}


def open_store(path, now=NOW, **kw):
    store = ck.CheckpointStore(path, identity(**kw), now=lambda: now)
    info = store.begin(workflow_deadline_seconds=14400.0, selection_deadline_seconds=10800.0)
    return store, info


class Crash(BaseException):
    """Stands in for the process dying: nothing after it runs, nothing is caught."""


# ------------------------------------------------------------------------------------- atomic + schema


def test_a_checkpoint_is_versioned_and_written_without_leaving_a_temporary_file(tmp_path):
    path = tmp_path / 'checkpoint.json'
    store, info = open_store(path)
    assert info['mode'] == 'fresh'
    raw = json.loads(path.read_text(encoding='utf-8'))
    assert raw['schema'] == ck.SCHEMA and raw['sha256'] and raw['body']['identity'] == identity()
    assert not list(tmp_path.glob('*.tmp'))


def test_a_crash_during_the_replace_leaves_the_previous_checkpoint_valid(tmp_path, monkeypatch):
    path = tmp_path / 'checkpoint.json'
    store, _ = open_store(path)
    before = path.read_bytes()

    def dying_replace(src, dst):
        raise OSError('disk gone')
    monkeypatch.setattr(os, 'replace', dying_replace)
    with pytest.raises(OSError):
        store.commit_attempt({'digest': 'a', 'round': 2, 'entry': 'E', 'target': 'a', 'goal_mode': 'M', 'horizon': 8,
                              'base_signature': ['x'], 'row': {'digest': 'a'}, 'seconds': 1.0})
    assert path.read_bytes() == before
    state, problem = ck.read(path)
    assert problem is None and state['attempts'] == []


@pytest.mark.parametrize('damage,problem', [
    (lambda b: b[:len(b) // 2], 'unreadable'),
    (lambda b: b'', 'unreadable'),
    (lambda b: b'not json at all', 'unreadable'),
    (lambda b: b.replace(b'"UP_1"', b'"UP_2"'), 'digest'),
    (lambda b: json.dumps({**json.loads(b), 'schema': 'other-v9'}).encode(), 'schema'),
])
def test_a_damaged_checkpoint_is_reported_with_its_reason_never_read_as_valid(tmp_path, damage, problem):
    path = tmp_path / 'checkpoint.json'
    open_store(path)
    path.write_bytes(damage(path.read_bytes()))
    state, found = ck.read(path)
    assert state is None and found == problem


def test_a_missing_checkpoint_is_reported_as_missing(tmp_path):
    assert ck.read(tmp_path / 'nope.json') == (None, 'missing')


def test_resuming_onto_a_corrupt_checkpoint_fails_closed(tmp_path):
    path = tmp_path / 'checkpoint.json'
    open_store(path)
    path.write_bytes(path.read_bytes()[:40])
    with pytest.raises(ck.CheckpointError) as raised:
        open_store(path)
    assert raised.value.code == 'unreadable'
    assert path.read_bytes()[:40]                                  # the damaged file is kept for inspection, not replaced


# ------------------------------------------------------------------------------------- fingerprints


def test_a_matching_identity_resumes_and_keeps_what_was_committed(tmp_path):
    path = tmp_path / 'checkpoint.json'
    store, _ = open_store(path)
    store.commit_attempt({'digest': 'a', 'round': 2, 'entry': 'E', 'target': 'a', 'goal_mode': 'M', 'horizon': 8,
                          'base_signature': ['s'], 'row': {'digest': 'a', 'search_complete': True}, 'seconds': 1.0})
    again, info = open_store(path, now=NOW + 50)
    assert info['mode'] == 'resumed' and info['mismatches'] == [] and info['resume_count'] == 1
    assert again.attempt('a', 2, 'E', 'a', 'M', 8, ['s'])['row']['search_complete'] is True


MISMATCH_FIELDS = ['dataset_id', 'config_identity', 'graph_fingerprint', 'catalog_fingerprint', 'parser_version',
                   'action_model_version', 'selector_version', 'contract_version', 'analysis_profile', 'ladder',
                   'limits', 'source_zip_sha256']


@pytest.mark.parametrize('field', MISMATCH_FIELDS)
def test_every_identity_field_that_differs_blocks_reuse_and_is_named(tmp_path, field):
    path = tmp_path / 'checkpoint.json'
    store, _ = open_store(path)
    store.commit_attempt({'digest': 'a', 'round': 2, 'entry': 'E', 'target': 'a', 'goal_mode': 'M', 'horizon': 8,
                          'base_signature': ['s'], 'row': {'digest': 'a'}, 'seconds': 1.0})
    changed = copy.deepcopy(identity()[field])
    changed = changed + 'X' if isinstance(changed, str) else {'changed': True}
    other, info = open_store(path, now=NOW + 50, **{field: changed})
    assert info['mode'] == 'fresh_after_mismatch'
    assert [m['field'] for m in info['mismatches']] == [field]
    assert info['mismatches'][0]['reason'] == 'identity_changed'
    assert other.attempt('a', 2, 'E', 'a', 'M', 8, ['s']) is None   # the old evidence is not reused


def test_a_mismatch_does_not_extend_the_deadline_or_turn_into_a_verdict(tmp_path):
    path = tmp_path / 'checkpoint.json'
    open_store(path)
    _, info = open_store(path, now=NOW + 5000, graph_fingerprint='other')
    assert info['deadline_at'] == NOW + 14400.0                    # still the original deadline
    assert 'unreachable' not in json.dumps(info) and 'non_adaptive' not in json.dumps(info)


def test_an_attempt_is_reused_only_for_the_same_pair_and_base_state(tmp_path):
    path = tmp_path / 'checkpoint.json'
    store, _ = open_store(path)
    store.commit_attempt({'digest': 'a', 'round': 2, 'entry': 'E', 'target': 'a', 'goal_mode': 'M', 'horizon': 8,
                          'base_signature': ['s'], 'row': {'digest': 'a'}, 'seconds': 1.0})
    for args in [('a', 2, 'E2', 'a', 'M', 8, ['s']), ('a', 2, 'E', 'a2', 'M', 8, ['s']), ('a', 2, 'E', 'a', 'M2', 8, ['s']),
                 ('a', 2, 'E', 'a', 'M', 9, ['s']), ('a', 2, 'E', 'a', 'M', 8, ['t']), ('a', 3, 'E', 'a', 'M', 8, ['s'])]:
        assert store.attempt(*args) is None
    assert store.attempt('a', 2, 'E', 'a', 'M', 8, ['s']) is not None


# ------------------------------------------------------------------------------------- deadline


def test_resume_never_regrants_the_deadline(tmp_path):
    path = tmp_path / 'checkpoint.json'
    open_store(path, now=NOW)
    store, info = open_store(path, now=NOW + 9000)
    assert info['started_at'] == NOW and info['deadline_at'] == NOW + 14400.0
    assert store.remaining('workflow', now=NOW + 9000) == 14400.0 - 9000
    assert store.remaining('selection', now=NOW + 9000) == 10800.0 - 9000


def test_an_exhausted_deadline_is_reported_as_exhausted_not_silently_extended(tmp_path):
    path = tmp_path / 'checkpoint.json'
    open_store(path, now=NOW)
    store, info = open_store(path, now=NOW + 20000)
    assert store.remaining('workflow', now=NOW + 20000) == 0.0 and info['deadline_exhausted'] is True


def test_the_runner_stops_with_a_deadline_stop_reason_when_the_persisted_deadline_has_passed(tmp_path):
    path = tmp_path / 'checkpoint.json'
    open_store(path, now=NOW)
    store, _ = open_store(path, now=NOW + 20000)
    seen = Recorder(lambda c, limits: complete(c))
    runner = deep_retry.DeepRetryRunner(None, {}, DEEP, gate=None, budgets=dict(sel.DEFAULT_BUDGETS),
                                        deadline=store.remaining('selection', now=NOW + 20000), clock=lambda: 0.0,
                                        survey_fn=seen, store=store)
    out = runner([base_row('a')])
    assert seen.calls == [] and runner.report['stop_reason'] == 'deadline'
    assert out[0]['search_complete'] is False and out[0]['reachable'] is None


# ------------------------------------------------------------------------------------- resume of the runner


def make_runner(path, survey_fn, now=NOW, progress=None, **kw):
    store, info = open_store(path, now=now, **kw)
    runner = deep_retry.DeepRetryRunner(None, {}, DEEP, gate=None, budgets=dict(sel.DEFAULT_BUDGETS), deadline=1e9,
                                        clock=lambda: 0.0, survey_fn=survey_fn, store=store, on_progress=progress,
                                        resume_info=info)
    return runner, store


def answer(candidate, limits):
    """Round 2 leaves everything unresolved; round 3 finishes `a` and `b`."""
    if limits['max_states'] < 150000:
        return {**candidate, 'search_status': 'inconclusive_timeout'}
    return complete(candidate)


def uninterrupted(tmp_path):
    seen = Recorder(answer)
    runner, _ = make_runner(tmp_path / 'ref.json', seen)
    rows = runner([base_row('a'), base_row('b')])
    return rows, [(c['digest'], c['limits']['max_states']) for c in seen.calls]


def test_a_crash_between_candidates_resumes_without_rerunning_the_committed_one(tmp_path):
    ref_rows, ref_calls = uninterrupted(tmp_path)
    path = tmp_path / 'checkpoint.json'
    first = Recorder(lambda c, limits: (_ for _ in ()).throw(Crash()) if c['digest'] == 'b' else answer(c, limits))
    runner, _ = make_runner(path, first)
    with pytest.raises(Crash):
        runner([base_row('a'), base_row('b')])
    second = Recorder(answer)
    runner2, _ = make_runner(path, second, now=NOW + 30)
    rows = runner2([base_row('a'), base_row('b')])
    assert ('a', 75000) not in [(c['digest'], c['limits']['max_states']) for c in second.calls]
    assert [(c['digest'], c['limits']['max_states']) for c in first.calls + second.calls
            if True][0:1] == [('a', 75000)]
    # every attempt of the uninterrupted run happened exactly once across the two processes
    combined = [(c['digest'], c['limits']['max_states']) for c in first.calls[:-1] + second.calls]
    assert combined == ref_calls
    assert [r['digest'] for r in rows] == [r['digest'] for r in ref_rows]
    assert [r['search_complete'] for r in rows] == [r['search_complete'] for r in ref_rows]
    assert runner2.report['resumed'] is True and runner2.report['reused_attempts'] == 1


def test_the_candidate_that_was_running_when_the_process_died_is_rerun_from_scratch(tmp_path):
    path = tmp_path / 'checkpoint.json'
    first = Recorder(lambda c, limits: (_ for _ in ()).throw(Crash()))
    runner, store = make_runner(path, first)
    with pytest.raises(Crash):
        runner([base_row('a')])
    state, problem = ck.read(path)
    assert problem is None and state['attempts'] == [] and state['in_flight']['digest'] == 'a'
    second = Recorder(answer)
    make_runner(path, second, now=NOW + 5)[0]([base_row('a')])
    assert (second.calls[0]['digest'], second.calls[0]['limits']['max_states']) == ('a', 75000)


def test_a_crash_after_the_commit_does_not_rerun_that_attempt(tmp_path):
    path = tmp_path / 'checkpoint.json'
    def dying_progress(report):
        if report['rounds'] and report['rounds'][-1]['candidates_attempted'] >= 1:   # right after attempt 1 committed
            raise Crash()
    first = Recorder(answer)
    runner, _ = make_runner(path, first, progress=dying_progress)
    with pytest.raises(Crash):
        runner([base_row('a'), base_row('b')])
    committed = ck.read(path)[0]['attempts']
    assert [(a['digest'], a['round']) for a in committed] == [('a', 2)]
    second = Recorder(answer)
    make_runner(path, second, now=NOW + 5)[0]([base_row('a'), base_row('b')])
    assert ('a', 75000) not in [(c['digest'], c['limits']['max_states']) for c in second.calls]


def test_the_retry_order_is_the_same_before_and_after_a_resume(tmp_path):
    _, ref_calls = uninterrupted(tmp_path)
    path = tmp_path / 'checkpoint.json'
    first = Recorder(lambda c, limits: (_ for _ in ()).throw(Crash()) if len(ck.read(path)[0]['attempts']) == 3 else answer(c, limits))
    runner, _ = make_runner(path, first)
    with pytest.raises(Crash):
        runner([base_row('a'), base_row('b')])
    second = Recorder(answer)
    make_runner(path, second, now=NOW + 5)[0]([base_row('a'), base_row('b')])
    done = [(a['digest'], a['round']) for a in ck.read(path)[0]['attempts']]
    assert done == [(d, {75000: 2, 150000: 3, 300000: 4}[s]) for d, s in ref_calls]


def test_a_base_row_that_changed_since_the_checkpoint_is_not_reused(tmp_path):
    path = tmp_path / 'checkpoint.json'
    make_runner(path, Recorder(answer))[0]([base_row('a')])
    again = Recorder(answer)
    runner, _ = make_runner(path, again, now=NOW + 5)
    runner([base_row('a', search_status='inconclusive_timeout')])      # round 1 now ended differently
    first_round = runner.report['rounds'][0]['candidates'][0]
    assert again.calls[0]['limits']['max_states'] == 75000 and first_round['reused_from_checkpoint'] is False


def test_a_fingerprint_mismatch_runs_everything_again_and_reports_why(tmp_path):
    path = tmp_path / 'checkpoint.json'
    make_runner(path, Recorder(answer))[0]([base_row('a')])
    again = Recorder(answer)
    runner, _ = make_runner(path, again, now=NOW + 5, graph_fingerprint='changed')
    runner([base_row('a')])
    assert again.calls and runner.report['resumed'] is False
    assert runner.report['resume']['mismatches'][0]['field'] == 'graph_fingerprint'


def test_the_report_carries_what_the_ui_needs_to_show_after_a_resume(tmp_path):
    path = tmp_path / 'checkpoint.json'
    make_runner(path, Recorder(answer))[0]([base_row('a')])
    runner, _ = make_runner(path, Recorder(answer), now=NOW + 40)
    runner([base_row('a')])
    report = runner.report
    assert report['resumed'] is True and report['resume']['resume_count'] == 1
    assert report['checkpoint_at'] and report['deadline_at'] == NOW + 14400.0
    assert report['elapsed_seconds'] == 40.0 and report['remaining_seconds'] == 14400.0 - 40


def test_the_final_checkpoint_records_the_stop_reason(tmp_path):
    path = tmp_path / 'checkpoint.json'
    make_runner(path, Recorder(answer))[0]([base_row('a')])
    assert ck.read(path)[0]['status'] == 'finished' and ck.read(path)[0]['stop_reason'] == 'all_resolved'


def test_only_public_survey_fields_are_persisted(tmp_path):
    path = tmp_path / 'checkpoint.json'
    seen = Recorder(lambda c, limits: complete({**c, '_enumeration': {'big': object}, '_audit': {'x': 1}}))
    make_runner(path, seen)[0]([base_row('a')])
    row = ck.read(path)[0]['attempts'][0]['row']
    assert not [k for k in row if k.startswith('_')]
