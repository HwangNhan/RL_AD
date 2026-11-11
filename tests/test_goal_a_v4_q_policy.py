"""Demo Q-policy layer: one canonical Q policy function with an explicit contract, a goal-aware filter that respects
failed_actions, a training wrapper that reproduces the C5 trainer bit for bit, and compact diagnostics. Synthetic data only;
reward, trainer and evaluator modules are not touched."""
import ast
from pathlib import Path

import pytest

from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.api import grounded_v4_q_policy as qp
from rladpath.env.goal_a_v3 import exact, training
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.analysis import analyze_research
from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.training.grounded_telemetry_v2 import q_sha256
from goal_a_v4_demo_fixtures import D, E, T, U, V, _facts, branch

HP = {'alpha': 0.5, 'gamma': 1.0, 'alpha_schedule': 'visit', 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
W = f'{D}-1103'


def env_of(facts):
    task = build_research_task(facts, E, T, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7)
    return make_env(facts, E, T, task)


def recovery_env():
    """Route 1: E controls U, an add-member through U's right on T. Route 2: E controls V, an add-member through V's right.
    W can only re-control U. With two steps left and every add-member through U failed, controlling W cannot reach the goal
    any more (W would still need V: 3 steps), while controlling V can (2 steps)."""
    return env_of(_facts({E: 'User', U: 'User', V: 'User', W: 'User', T: 'Group'},
                         [(E, 'GenericAll', U), (U, 'GenericAll', T), (E, 'GenericAll', W), (W, 'GenericAll', U),
                          (E, 'GenericAll', V), (V, 'GenericAll', T)]))


def find(env, type_, source, target):
    return [a for a, x in env.actions_dict.items() if x['type'] == type_ and x.get('source') == source and x.get('target') == target]


def after_u_fails(env):
    s = env.initial_state()
    s = env.next_state(s, find(env, 'CONTROL_OBJECT', E, U)[0], 'success')
    via_u = [a for a, x in env.actions_dict.items() if x['type'] == 'ADD_MEMBER' and x.get('permission_holder') == U]
    for a in via_u:
        s = env.next_state(s, a, 'failure')
    from dataclasses import replace
    return replace(s, ad_state=replace(s.ad_state, remaining_steps=2)), via_u


# ------------------------------------------------------------------ failed-aware goal filter
def test_failed_aware_filter_drops_a_dead_recovery_branch_and_keeps_the_live_one():
    env = recovery_env()
    s, via_u = after_u_fails(env)
    to_w, to_v = find(env, 'CONTROL_OBJECT', E, W)[0], find(env, 'CONTROL_OBJECT', E, V)[0]
    old = training.TrainView(env)._filter.legal_actions(s)          # the C5 filter, built exactly as C5's TrainView builds it
    new = qp.FailedAwareGoalFilter(env).legal_actions(s)
    assert to_w in old                                   # the C5 filter keeps it: its reachability ignores failed_actions
    assert to_w not in new and to_v in new               # dead branch dropped, live recovery branch kept
    assert not set(via_u) & set(new)                     # a failed edge is never offered again


def test_same_ad_state_with_different_failed_actions_gives_different_results_and_memo_does_not_leak():
    env = recovery_env()
    s_fail, _ = after_u_fails(env)
    s_ok = env.next_state(env.initial_state(), find(env, 'CONTROL_OBJECT', E, U)[0], 'success')
    f = qp.FailedAwareGoalFilter(env)
    to_w = find(env, 'CONTROL_OBJECT', E, W)[0]
    first = f.legal_actions(s_fail)
    second = f.legal_actions(s_ok)
    assert to_w not in first
    assert set(first) != set(second)
    assert f.legal_actions(s_fail) == first                 # memo keyed by (ad_state, failed_actions)


def test_failed_aware_filter_never_offers_illegal_actions_and_keeps_the_c5_fallback_at_a_dead_end():
    env = env_of(branch())
    f = qp.FailedAwareGoalFilter(env)
    s = env.initial_state()
    assert set(f.legal_actions(s)) <= set(env.real_legal_actions(s))
    # every real action failed: nothing reaches the goal, the filter returns the (empty) real legal list
    for a in env.real_legal_actions(s):
        s = env.next_state(s, a, 'failure')
    assert f.legal_actions(s) == env.real_legal_actions(s)


def test_demo_train_view_adds_stop_only_when_the_env_allows_it():
    env = env_of(branch())
    view = qp.DemoTrainView(env, filter_mode='failed_aware')
    s = env.initial_state()
    assert view.legal_actions(s)[-1] == STOP_ACTION_ID and env.can_stop(s)


# ------------------------------------------------------------------ training wrapper and canonical policy
def test_c5_training_wrapper_reproduces_the_c5_trainer_bit_for_bit():
    env = env_of(branch())
    table, _ = training.train(env, 3, HP, 60)
    t2, diag = qp.train(env, 3, HP, 60, filter_mode='c5', checkpoints=(20, 60))
    assert q_sha256(t2) == q_sha256(table)
    assert sorted(diag['checkpoints']) == [20, 60]


def test_the_c5_policy_contract_reproduces_the_research_q_policy_metrics():
    facts = branch()
    research = analyze_research(facts, E, T, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7, q_seed=3, hp=HP, episodes=60)
    env = env_of(facts)
    table, _ = training.train(env, 3, HP, 60)
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)
    got = {k: v for k, v in exact.evaluate(env, choose).items() if k not in ('choose', 'stats')}
    assert got == research['metrics']['q']


def test_every_contract_documents_its_semantics():
    for name, c in qp.CONTRACTS.items():
        for field in ('actionSource', 'filter', 'untriedActions', 'unseenStateFallback', 'tieBreak', 'stop', 'trainingFilter'):
            assert c[field], (name, field)
    assert qp.C5_CONTRACT == 'goal-a-v4-demo-q-policy-c5-v1'


def test_policy_counts_fallbacks_and_reads_no_dp_or_reward_oracle():
    env = env_of(branch())
    table, tel = training.train(env, 3, HP, 5)
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)
    exact.evaluate(env, choose)
    assert set(choose.stats) >= {'decisions', 'fallback_unseen_state'}
    tree = ast.parse(Path(qp.__file__).read_text(encoding='utf8'))
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {'solve', 'dp', 'verify_task', 'bounded_shortest_distance', 'reach_within'}


def test_diagnostics_are_compact_and_separate_detection_from_failure():
    env = env_of(branch())
    table, tel = qp.train(env, 3, HP, 80, filter_mode='c5', checkpoints=(40, 80))
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)
    d = qp.diagnostics(env, table, tel, choose, contract=qp.C5_CONTRACT)
    for k in ('policyContract', 'filterContract', 'seed', 'checkpoints', 'episodeEnds', 'stateVisits', 'actionTrials',
              'fallback', 'decisionPoints', 'tdErrorSummary', 'unseenStateRate'):
        assert k in d, k
    assert set(d['episodeEnds']) >= {'goal', 'detected', 'failure_other', 'horizon', 'dead_end', 'stop'}
    assert sum(d['episodeEnds'].values()) == 80


def test_diagnostics_report_the_fallbacks_of_one_evaluation_not_their_own_walk():
    """UAT regression: diagnostics walks the policy itself; its own calls must not be added to the reported counters
    (the Learning tab showed 0 / 40 decisions next to a final checkpoint of 0 / 20)."""
    env = env_of(branch())
    table, tel = qp.train(env, 3, HP, 80, filter_mode='c5', checkpoints=(80,))
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)
    exact.evaluate(env, choose)
    once = dict(choose.stats)
    d = qp.diagnostics(env, table, tel, choose, contract=qp.C5_CONTRACT)
    assert d['fallback']['decisions'] == once['decisions'] == d['checkpoints']['80']['decisions']
    assert d['fallback']['fallback_unseen_state'] == once['fallback_unseen_state'] == d['checkpoints']['80']['fallbackUnseenState']


def test_demo_analysis_uses_the_canonical_policy_for_every_consumer():
    tree = ast.parse(Path(demo.__file__).read_text(encoding='utf8'))
    inline = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'q_policy']
    assert inline == [], 'Q policy must come from grounded_v4_q_policy.make_policy'
    assert 'make_policy' in Path(demo.__file__).read_text(encoding='utf8')


def test_a_new_job_result_and_every_export_carry_the_q_policy_contract_and_diagnostics(tmp_path, monkeypatch):
    from rladpath.api import grounded_v4_api
    from test_goal_a_v4_demo_fixed_h8 import _store, run
    result = run(branch())
    # new jobs: the T2 production contract (rl_goal_a_v4_t2_engineering_release_v1; before: C5)
    assert result['q_policy_contract'] == demo.Q_POLICY_CONTRACT == qp.T2_PRODUCTION_CONTRACT
    d = result['q_diagnostics']
    assert d['policyContract'] == qp.T2_PRODUCTION_CONTRACT and sum(d['episodeEnds'].values()) == result['episodes']
    assert set(d['checkpoints']) and all(isinstance(k, str) and int(k) <= result['episodes'] for k in d['checkpoints'])
    job = '5' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION})
    body = grounded_v4_api.export(job, 'json')
    assert body['q_policy_contract'] == qp.T2_PRODUCTION_CONTRACT and body['q_diagnostics']['policyContract'] == qp.T2_PRODUCTION_CONTRACT
    assert 'q_policy_contract' in grounded_v4_api.export(job, 'csv').body.decode().splitlines()[0]
    md = grounded_v4_api.export(job, 'md').body.decode()
    assert '## Q-learning diagnostics (measured)' in md and f'| q_policy_contract | `{qp.T2_PRODUCTION_CONTRACT}` |' in md


def test_a_new_demo_result_survives_the_worker_digest_round_trip(tmp_path):
    """UAT regression: the worker digests the in-memory result, the supervisor digests the JSON it reads back. Any key that
    JSON rewrites (e.g. an int checkpoint key -> str, which also re-sorts 10000 before 5000) makes every new job 'worker_failed'."""
    import json
    from rladpath.api import grounded_v4_api, grounded_v4_worker
    from test_goal_a_v4_demo_fixed_h8 import run
    result = run(branch())
    grounded_v4_worker._write_json(tmp_path / 'result.json', result)          # exactly the worker's write path
    grounded_v4_worker._write_json(tmp_path / 'result.sha256.json', {'sha256': grounded_v4_worker._object_digest(result)})
    assert grounded_v4_api._verified_result(tmp_path) is not None             # exactly the supervisor's read path
    assert json.loads(json.dumps(result)) == result                           # JSON-stable: no int keys, tuples or NaN


# ------------------------------------------------------------------ closure v1: instrumentation must never change training
def test_instrumentation_on_or_off_gives_the_same_q_table_and_metrics():
    """Checkpoint snapshots and the training-view counters only read: the Q table (SHA) and the exact metrics of the policy
    are identical with checkpoints on or off, and identical to the plain C5 trainer."""
    env = env_of(branch())
    plain, _ = training.train(env, 3, HP, 120)
    off, _ = qp.train(env, 3, HP, 120, filter_mode='c5')
    on, tel = qp.train(env, 3, HP, 120, filter_mode='c5', checkpoints=(10, 60, 120))
    assert q_sha256(plain) == q_sha256(off) == q_sha256(on)
    assert set(tel['checkpoints']) == {10, 60, 120} and q_sha256(tel['checkpoints'][120]) == q_sha256(on)
    m_off = exact.evaluate(env, qp.make_policy(env, off, qp.C5_CONTRACT))
    m_on = exact.evaluate(env, qp.make_policy(env, on, qp.C5_CONTRACT))
    assert {k: m_off[k] for k in ('return', 'p_goal', 'p_detected')} == {k: m_on[k] for k in ('return', 'p_goal', 'p_detected')}


def test_a_diagnostics_exception_never_loses_the_job_or_changes_its_result(monkeypatch):
    """Robustness: diagnostics run after training and evaluation; if they fail, the job still completes with identical
    metrics and Q SHA, and q_diagnostics says 'unavailable' with the error type only (no traceback)."""
    from test_goal_a_v4_demo_fixed_h8 import run
    normal = run(branch())

    def boom(*a, **k):
        raise RuntimeError('diagnostics failed at C:/secret/path')
    monkeypatch.setattr(qp, 'diagnostics', boom)
    broken = run(branch())
    assert broken['status'] == 'complete'
    assert broken['q_sha256'] == normal['q_sha256'] and broken['metrics'] == normal['metrics']
    assert broken['q_diagnostics'] == {'schema': qp.DIAGNOSTICS_SCHEMA, 'status': 'unavailable', 'errorType': 'RuntimeError'}
    def strip(r):  # q_diagnostics differ by design; the verifier's wall-clock runtimeSeconds differs between any two runs
        out = {k: v for k, v in r.items() if k != 'q_diagnostics'}
        out['choke_verification'] = {**out['choke_verification'], 'coverage': {k: v for k, v in out['choke_verification']['coverage'].items() if k != 'runtimeSeconds'}}
        return out
    assert strip(broken) == strip(normal)


def test_diagnostics_v2_report_coverage_margins_and_checkpoint_gaps():
    env = env_of(branch())
    table, tel = qp.train(env, 3, HP, 80, filter_mode='c5', checkpoints=(40, 80))
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)
    m = exact.evaluate(env, choose)
    dp = exact.solve(env)['value']
    d = qp.diagnostics(env, table, tel, choose, contract=qp.C5_CONTRACT, dp_value=dp)
    assert d['schema'] == qp.DIAGNOSTICS_SCHEMA == 'goal-a-v4-q-diagnostics-v2' and d['status'] == 'complete'
    cov = d['coverage']
    assert cov['exact'] is True and 0 < cov['visitedStates'] <= cov['reachableDecisionStates']
    assert 0 <= cov['stateCoverage'] <= 1 and 0 <= cov['stateActionCoverage'] <= 1
    assert cov['validStateActionPairs'] >= cov['visitedValidPairs'] and cov['unvisitedValidPairs'] == cov['validStateActionPairs'] - cov['visitedValidPairs']
    assert cov['visitsPerState']['min'] <= cov['visitsPerState']['median'] <= cov['visitsPerState']['max']
    dec = d['decisions']
    assert dec['seenState'] + dec['unseenState'] == dec['total'] == d['fallback']['decisions'] and dec['unseenState'] == d['fallback']['fallback_unseen_state']
    assert dec['qTies'] >= 0 and (dec['marginMedian'] is None or dec['marginMedian'] >= 0)
    assert d['stopEpisodeShare'] == pytest.approx(d['episodeEnds']['stop'] / 80)
    for c in d['checkpoints'].values():
        assert c['dp_minus_q'] >= -1e-9 and len(c['qSha256']) == 64 and 0 <= c['fallbackRate'] <= 1
    assert d['checkpoints']['80']['qSha256'] == q_sha256(table) and d['checkpoints']['80']['return'] == pytest.approx(m['return'])
