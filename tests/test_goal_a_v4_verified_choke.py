"""Contract goal-a-v4-verified-choke-v1: a verified security choke point is an action edge whose removal ALONE, from the
original environment, makes Goal A unreachable within H = 8. Occupancy never decides a classification.
Synthetic topologies only (tests/goal_a_v4_choke_fixtures.py); no demo name or SID is used."""
import json

import pytest

from rladpath.api import goal_a_v4_verified_choke as vc
from rladpath.env.goal_a_v3 import exact
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, KERBEROS_PROFILE
import goal_a_v4_choke_fixtures as fx

SHA = 'c' * 64


def context(facts, **kw):
    return vc.build_context(facts, fx.E, fx.T, dataset_sha256=SHA, profile=FULL_PROFILE, manifest_seed=7, **kw)


def run(facts, *, sets=None, **kw):
    ctx = context(facts, **kw)
    if ctx.env is None:
        return ctx, vc.verify_task(ctx, occupancy={}, remediation_sets={})
    dp = exact.solve(ctx.env)
    occupancy = vc.policy_occupancy(ctx.env, vc.deterministic_policies(ctx.env, dp['choose']))
    sets = vc.top_k_sets(ctx.env, occupancy) if sets is None else sets
    return ctx, vc.verify_task(ctx, occupancy=occupancy, remediation_sets=sets)


def by_kind(payload, kind, target=None):
    return [r for r in payload['edges'] if r['actionType'] == kind and (target is None or r['targetSid'] == target)]


def keys(rows):
    return sorted(r['edgeKey'] for r in rows)


# ---------------------------------------------------------------- A: shared suffix
def test_shared_suffix_edges_are_the_only_verified_chokes():
    ctx, p = run(fx.shared_suffix())
    assert p['status'] == 'VERIFIED' and p['baseline']['dStar'] == 3 and p['horizon'] == 8
    chokes = p['verifiedStructuralChokes']
    assert keys(chokes) == keys(by_kind(p, 'ADMIN_ACCESS') + by_kind(p, 'SESSION_CREDENTIAL_ACCESS', fx.DA))
    for r in chokes:
        assert r['reachableAfter'] is False and r['dStarAfter'] is None and r['witnessAfter'] is None
        assert r['pGoalAfter'] == 0.0 and r['classification'] == vc.VERIFIED and r['isAction'] is True
        assert r['fullModelCheck'] == vc.FULL_MODEL_UNREACHABLE and r['verificationLevel'] == vc.FULL_MODEL_PROVEN
    for first in by_kind(p, 'CONTROL_OBJECT'):          # the two different first edges
        assert first['classification'] != vc.VERIFIED and first['reachableAfter'] is True
        other = fx.A2 if first['targetSid'] == fx.A1 else fx.A1
        assert first['witnessAfter'] and first['witnessReplay'] is True
        assert any(ctx.env.actions_dict[a]['target'] == other for a in first['witnessAfter'])


# ---------------------------------------------------------------- B: parallel disjoint paths
def test_parallel_disjoint_paths_have_no_single_edge_choke_and_hotspots_stay_hotspots():
    ctx, p = run(fx.parallel_disjoint())
    assert p['verifiedStructuralChokes'] == [] and p['singleEdgeChokeStatus'] == 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE'
    assert p['coverage']['singleEdgeSearch'] == 'EXHAUSTIVE' and p['coverage']['complete'] is True
    hotspots = [h for rows in p['policyHotspotsByMethod'].values() for h in rows]
    assert hotspots and all(h['verificationClassification'] != vc.VERIFIED for h in hotspots)
    assert all(h['reachableAfter'] is True for h in hotspots)
    for row in p['remediationSets']:                       # every top-k set leaves the other route open
        if row['setReachableAfter']:
            assert row['setEffective'] is False and row['bypassWitness'] and row['bypassWitnessReplay'] is True


# ---------------------------------------------------------------- C: multi-edge cut
def test_two_edge_cut_is_reported_as_a_minimal_cut_set_not_as_single_chokes():
    ctx, p = run(fx.two_edge_cut())
    assert p['verifiedStructuralChokes'] == []
    pair = sorted(by_kind(p, 'CONTROL_OBJECT'), key=lambda r: r['edgeKey'])
    assert len(pair) == 2 and all(r['reachableAfter'] is True for r in pair)
    cuts = p['verifiedMinimalCutSets']
    assert [c['edgeKeys'] for c in cuts] == [[r['edgeKey'] for r in pair]]
    assert cuts[0]['reachableAfter'] is False and cuts[0]['minimal'] is True and cuts[0]['size'] == 2
    assert p['coverage']['pairSearch'] == 'EXHAUSTIVE_PAIRS_OF_NON_CHOKE_CANDIDATES'


def test_effective_set_with_redundant_edges_is_not_minimal():
    ctx = context(fx.shared_suffix())
    admin = next(a for a, v in ctx.env.actions_dict.items() if v['type'] == 'ADMIN_ACCESS')
    first = sorted(a for a, v in ctx.env.actions_dict.items() if v['type'] == 'CONTROL_OBJECT')
    _, p = run(fx.shared_suffix(), sets={'probe': [admin, first[0]], 'firsts': first})
    probe = next(r for r in p['remediationSets'] if r['method'] == 'probe')
    assert probe['setEffective'] is True and probe['setMinimal'] is False
    assert probe['minimalSubset'] == [admin] and probe['redundantEdgeIds'] == [first[0]]
    firsts = next(r for r in p['remediationSets'] if r['method'] == 'firsts')
    assert firsts['setEffective'] is True and firsts['setMinimal'] is True     # both first edges together cut


# ---------------------------------------------------------------- D/E: supporting MemberOf and state_added membership
def test_memberof_is_a_supporting_relation_never_a_candidate_and_never_changes_d_star():
    ctx, p = run(fx.shared_suffix())
    assert all(r['edgeClass'] == 'modeled_action' and r['actionType'] != 'MEMBER_OF' for r in p['edges'])
    rel = {(r['sourceSid'], r['targetSid']): r for r in p['supportingBottleneckRelations']}
    goal = rel[(fx.DA, fx.T)]
    assert goal['edgeClass'] == 'supporting_relation' and goal['isAction'] is False and goal['relation'] == 'MemberOf'
    assert goal['appearsOnAllVerifiedWitnesses'] is True and goal['reachableAfterRemovingSnapshotMembership'] is False
    assert p['baseline']['dStar'] == 3 and len(p['baseline']['witness']) == 3
    assert not any(r['actionId'].startswith('membership:') for r in p['edges'])


def test_state_added_membership_has_provenance_and_blocking_its_producer_removes_it():
    ctx, p = run(fx.add_member_route())
    add = by_kind(p, 'ADD_MEMBER')
    assert add and all(r['classification'] == vc.VERIFIED for r in add)
    produced = [r for r in p['supportingBottleneckRelations'] if r['source'] == 'state_added']
    assert produced and produced[0]['producerActionId'] in {r['actionId'] for r in add}
    assert produced[0]['reachableAfterRemovingSnapshotMembership'] is None      # not a snapshot fact: never fabricated


# ---------------------------------------------------------------- F/G: STOP and cycles
def test_stop_is_never_an_edge_or_a_candidate():
    ctx, p = run(fx.shared_suffix())
    assert STOP_ACTION_ID not in {r['actionId'] for r in p['edges']}
    assert all(STOP_ACTION_ID not in {h['actionId'] for h in rows} for rows in p['policyHotspotsByMethod'].values())
    eligible, excluded, counts = vc.enumerate_candidates(ctx.facts, {STOP_ACTION_ID: {'type': 'STOP'}}, entry=fx.E,
                                                         target=fx.T, profile=FULL_PROFILE)
    assert eligible == [] and counts == {'STOP_NOT_AN_EDGE': 1}
    with pytest.raises(ValueError):
        vc.counterfactual(ctx, {STOP_ACTION_ID})


def _stable(p):
    p = json.loads(json.dumps(p, sort_keys=True))
    p['coverage'].pop('runtimeSeconds')
    return p


def test_cycles_terminate_without_duplicate_edges_and_are_deterministic():
    _, first = run(fx.cyclic())
    _, second = run(fx.cyclic())
    assert _stable(first) == _stable(second)
    ids = [r['edgeKey'] for r in first['edges']]
    assert len(ids) == len(set(ids)) and first['status'] == 'VERIFIED'


# ---------------------------------------------------------------- H/I: baseline states
def test_unreachable_baseline_certifies_nothing():
    _, p = run(fx.unreachable())
    assert p['status'] == 'BASELINE_UNREACHABLE' and p['verifiedStructuralChokes'] == [] and p['edges'] == []


def test_task_already_at_goal_has_no_attack_choke():
    _, p = run(fx.already_goal())
    assert p['status'] == 'ALREADY_GOAL' and p['verifiedStructuralChokes'] == [] and p['edges'] == []


# ---------------------------------------------------------------- J: invalid candidates
def test_invalid_candidates_are_excluded_with_reason_codes():
    facts = fx.shared_suffix()
    actions = {
        'a_ok': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.A1, 'capability': 'GenericAll'},
        'a_dup': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.A1, 'capability': 'GenericAll'},
        'a_unknown': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.D + '-9999', 'capability': 'GenericAll'},
        'a_cross': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.OTHER_DOMAIN_USER, 'capability': 'GenericAll'},
        'a_member': {'type': 'MEMBER_OF', 'source': fx.A1, 'target': fx.G, 'capability': 'MemberOf'},
        'a_display': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.A2, 'capability': 'GenericAll', 'display_only': True},
        'a_kerb': {'type': 'CONTROL_OBJECT', 'source': fx.E, 'target': fx.A2, 'capability': 'GenericAll'},
    }
    disabled = fx._facts(dict(facts.base.types), dict(facts.base.member_of), enabled={fx.A2: False})
    eligible, excluded, counts = vc.enumerate_candidates(facts, actions, entry=fx.E, target=fx.T, profile=FULL_PROFILE)
    reasons = {r['actionId']: r['reason'] for r in excluded}
    assert reasons['a_unknown'] == 'INVALID_ENDPOINT' and reasons['a_member'] == 'SUPPORTING_RELATION_NOT_ACTION'
    assert reasons['a_display'] == 'DISPLAY_ONLY_EDGE'
    assert {reasons.get('a_dup'), reasons.get('a_ok')} == {None, 'DUPLICATE_ACTION_IDENTITY'}
    facts_cross = fx._facts({**facts.base.types, fx.OTHER_DOMAIN_USER: 'User'}, dict(facts.base.member_of))
    _, excluded2, _ = vc.enumerate_candidates(facts_cross, {'a_cross': actions['a_cross']}, entry=fx.E, target=fx.T, profile=FULL_PROFILE)
    assert excluded2[0]['reason'] == 'CROSS_DOMAIN_ENDPOINT'
    _, excluded3, _ = vc.enumerate_candidates(disabled, {'a_kerb': actions['a_kerb']}, entry=fx.E, target=fx.T, profile=FULL_PROFILE)
    assert excluded3[0]['reason'] == 'DISABLED_ENDPOINT'
    _, excluded4, _ = vc.enumerate_candidates(facts, {'a_ok': actions['a_ok']}, entry=fx.E, target=fx.T, profile=KERBEROS_PROFILE)
    assert excluded4[0]['reason'] == 'PROFILE_DISALLOWED'


# ---------------------------------------------------------------- K: cache identity
def test_counterfactual_cache_key_separates_blocked_sets_horizons_and_contracts():
    base = dict(dataset_sha256=SHA, task_identity={'entry': fx.E}, model_digest='m', horizon=8,
                contract=vc.VERIFICATION_CONTRACT, blocked=['a'], config_sha256='c')
    k = vc.counterfactual_cache_key(**base)
    assert k == vc.counterfactual_cache_key(**base)
    assert k != vc.counterfactual_cache_key(**{**base, 'blocked': ['b']})
    assert k != vc.counterfactual_cache_key(**{**base, 'blocked': ['a', 'b']})
    assert k != vc.counterfactual_cache_key(**{**base, 'horizon': 4})
    assert k != vc.counterfactual_cache_key(**{**base, 'contract': 'goal-a-v4-demo-fixed-h8-myopic-v1'})
    assert vc.counterfactual_cache_key(**{**base, 'blocked': ['b', 'a']}) == vc.counterfactual_cache_key(**{**base, 'blocked': ['a', 'b']})


def test_same_counterfactual_is_a_cache_hit_with_identical_content():
    ctx = context(fx.shared_suffix())
    a = sorted(ctx.env.actions_dict)[0]
    first = vc.counterfactual(ctx, {a})
    second = vc.counterfactual(ctx, {a})
    assert second is first and ctx.cache_hits == 1
    other = vc.counterfactual(ctx, {sorted(ctx.env.actions_dict)[1]})
    assert other['blocked'] != first['blocked']


def test_every_counterfactual_starts_from_the_original_environment():
    ctx = context(fx.shared_suffix())
    seen = []
    real = vc.remove_edges

    def spy(env, blocked):
        assert env is ctx.env and not env.base_env.removed      # never a previously modified copy
        seen.append(frozenset(blocked))
        return real(env, blocked)
    vc.remove_edges, saved = spy, vc.remove_edges
    try:
        for a in sorted(ctx.env.actions_dict):
            vc.counterfactual(ctx, {a})
    finally:
        vc.remove_edges = saved
    assert seen == [frozenset({a}) for a in sorted(ctx.env.actions_dict)]


# ---------------------------------------------------------------- L: failures never become chokes
def test_time_budget_exhaustion_is_inconclusive_never_verified():
    ticks = iter(range(0, 10_000, 5))
    _, p = run(fx.shared_suffix(), budget_seconds=1, clock=lambda: next(ticks))
    assert p['verifiedStructuralChokes'] == [] and p['inconclusive']
    assert all(r['classification'] == vc.INCONCLUSIVE for r in p['edges'])
    assert p['status'] == 'INCONCLUSIVE_TASK' and p['coverage']['complete'] is False
    assert p['singleEdgeChokeStatus'] == 'INCONCLUSIVE'


def test_solver_exception_is_inconclusive_never_verified(monkeypatch):
    real = exact.solve
    calls = {'n': 0}

    def flaky(env, **kw):
        calls['n'] += 1
        if env.base_env.removed:
            raise RuntimeError('boom')
        return real(env, **kw)
    monkeypatch.setattr(vc.exact, 'solve', flaky)
    _, p = run(fx.shared_suffix())
    assert p['verifiedStructuralChokes'] == [] and all(r['classification'] == vc.INCONCLUSIVE for r in p['edges'])
    assert all(r['reason'].startswith('verifier_exception') for r in p['edges'])


def test_full_model_disagreement_is_inconclusive(monkeypatch):
    monkeypatch.setattr(vc, '_full_model_check', lambda ctx, blocked: {'fullModelCheck': vc.FULL_MODEL_PATH_FOUND})
    _, p = run(fx.shared_suffix())
    assert p['verifiedStructuralChokes'] == []
    assert {r['reason'] for r in p['edges'] if r['classification'] == vc.INCONCLUSIVE} == {'slice_and_full_model_disagree'}


def test_verifier_never_modifies_the_original_environment():
    ctx, p = run(fx.shared_suffix())
    assert not ctx.env.base_env.removed and p['coverage']['counterfactualsRun'] > len(p['edges'])


# ---------------------------------------------------------------- L: 41-task runner writes atomically and resumes
def _runner():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / 'scripts/r3_probes/v4_verified_choke_run.py'
    spec = importlib.util.spec_from_file_location('v4_verified_choke_run', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runner_resumes_after_an_interruption_and_redoes_a_torn_write(tmp_path):
    runner = _runner()
    calls = []

    def crashing(i):
        calls.append(i)
        if i == 2:
            raise RuntimeError('worker died')
        return {'task_index': i}
    with pytest.raises(RuntimeError):
        runner.run_tasks(range(4), tmp_path, crashing)
    assert sorted(p.name for p in (tmp_path / 'task_results').glob('task_??.json')) == ['task_00.json', 'task_01.json']
    assert not list((tmp_path / 'task_results').glob('*.tmp'))
    (tmp_path / 'task_results' / 'task_01.json').write_text('{"task_index": 99}\n', encoding='utf8')   # torn / edited
    summary = runner.run_tasks(range(4), tmp_path, lambda i: {'task_index': i})
    assert summary == {'skipped_verified': [0], 'ran': [1, 2, 3]}
    assert runner.read_verified(tmp_path / 'task_results' / 'task_01.json') == {'task_index': 1}


# ---------------------------------------------------------------- full-model proof gate
def test_state_limit_is_never_verified_and_never_complete(monkeypatch):
    monkeypatch.setattr(vc, '_full_model_check', lambda ctx, blocked: {'fullModelCheck': vc.STATE_LIMIT_NOT_CHECKED})
    _, p = run(fx.shared_suffix())
    assert p['verifiedStructuralChokes'] == [] and p['status'] == 'INCONCLUSIVE_TASK' and p['coverage']['complete'] is False
    unproven = [r for r in p['edges'] if r['classification'] == vc.INCONCLUSIVE_FULL]
    assert {r['actionType'] for r in unproven} == {'ADMIN_ACCESS', 'SESSION_CREDENTIAL_ACCESS'}
    assert all(r['reason'] == 'INCONCLUSIVE_FULL_MODEL_NOT_VERIFIED:STATE_LIMIT_NOT_CHECKED' for r in unproven)
    assert p['coverage']['stateLimitNotChecked'] == 2
    assert all(s['setEffective'] is None for s in p['remediationSets'] if s['status'] == 'INCONCLUSIVE')


def test_unproven_minimality_probe_makes_the_set_inconclusive(monkeypatch):
    ctx = context(fx.shared_suffix())
    admin = next(a for a, v in ctx.env.actions_dict.items() if v['type'] == 'ADMIN_ACCESS')
    first = sorted(a for a, v in ctx.env.actions_dict.items() if v['type'] == 'CONTROL_OBJECT')
    real = vc._full_model_check

    def only_full_set(ctx, blocked):            # the whole set is proven, a smaller unreachable probe is not
        return real(ctx, blocked) if len(blocked) == 3 else {'fullModelCheck': vc.STATE_LIMIT_NOT_CHECKED}
    monkeypatch.setattr(vc, '_full_model_check', only_full_set)
    _, p = run(fx.shared_suffix(), sets={'probe': [admin] + first})
    row = p['remediationSets'][0]
    assert row['status'] == 'INCONCLUSIVE' and row['setMinimal'] is None and row['setEffective'] is None


def test_every_reported_result_carries_a_full_model_proof():
    for build in (fx.shared_suffix, fx.parallel_disjoint, fx.two_edge_cut, fx.add_member_route, fx.cyclic):
        _, p = run(build())
        for r in p['edges']:
            assert r['verificationLevel'] == vc.FULL_MODEL_PROVEN
            assert r['fullModelCheck'] in (vc.FULL_MODEL_UNREACHABLE, vc.FULL_MODEL_WITNESS_REPLAYED)
        for c in p['verifiedMinimalCutSets']:
            assert c['verificationLevel'] == vc.FULL_MODEL_PROVEN and c['minimalityProofLevel'] == vc.FULL_MODEL_PROVEN
        for s in p['remediationSets']:
            assert s['verificationLevel'] == vc.FULL_MODEL_PROVEN
        assert 'NOT_RUN_FOR_REACHABILITY_PROBE' not in json.dumps(p) and p['coverage']['stateLimitNotChecked'] == 0


def _all_reachable_states(base, horizon):
    from dataclasses import replace
    start = replace(base.initial_state(), remaining_steps=horizon)
    seen, frontier = {start.key(): start}, [start]
    for _ in range(horizon):
        nxt = []
        for state in frontier:
            for a in base.get_available_actions(state):
                t = base.successor(state, a)
                if t.key() not in seen:
                    seen[t.key()] = t
                    nxt.append(t)
        frontier = nxt
    return list(seen.values())


def test_monotone_fixed_point_covers_every_reachable_state_for_every_single_block():
    """Property behind the full-model proof: the closure reaches the goal iff some exhaustively enumerated state
    (H = 12, beyond the task horizon) does, and when it does not, every reachable state lies inside the fixed point."""
    for build in (fx.shared_suffix, fx.parallel_disjoint, fx.two_edge_cut, fx.add_member_route, fx.cyclic):
        ctx = context(build())
        for blocked in [set()] + [{a} for a in sorted(ctx.env.actions_dict)]:
            reached, _, top = vc.monotone_closure(ctx.full_base(blocked))
            states = _all_reachable_states(ctx.full_base(blocked), 12)
            assert reached == any(ctx.full_base(blocked).is_goal(s) for s in states)
            if not reached:                       # the proof uses only this branch: there the loop ran to the fixed point
                for state in states:
                    for f, v in vc._fields(state).items():
                        assert v <= getattr(top, f)


def test_monotone_closure_agrees_with_exact_bounded_search_on_every_single_block():
    from rladpath.env.goal_a_v3.model import d_star
    for build in (fx.shared_suffix, fx.parallel_disjoint, fx.two_edge_cut, fx.add_member_route, fx.cyclic):
        ctx = context(build())
        for a in sorted(ctx.env.actions_dict):
            reached, _, _ = vc.monotone_closure(ctx.full_base({a}))
            distance, _ = d_star(ctx.full_base({a}), 8)
            assert reached == (distance is not None)       # here every closure path fits in H = 8


def test_a_successor_that_removes_an_effect_is_detected_not_trusted():
    from dataclasses import replace
    ctx = context(fx.shared_suffix())
    base = ctx.full_base(set())
    real = base.successor

    def lossy(state, a):                          # a fake model whose transition drops a controlled account
        t = real(state, a)
        return replace(t, accounts=frozenset()) if base.actions_dict[a]['type'] == 'ADMIN_ACCESS' else t
    base.successor = lossy
    with pytest.raises(vc.InconclusiveVerification, match='non_monotone_successor'):
        vc.monotone_closure(base)


# ---------------------------------------------------------------- 41-task report consistency (mandatory)
def _report_module():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / 'scripts/r3_probes/v4_verified_choke_report.py'
    spec = importlib.util.spec_from_file_location('v4_verified_choke_report', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(**over):
    task = lambda i, status: {'scope': f'ADSYNTH_TASK_{i:02d}', 'singleEdgeChokeStatus': status}
    base = {'tasks': 3, 'single_edge_choke_status_counts': {'FOUND': 2, 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE': 1},
            'tasks_without_single_edge_choke': [{'scope': 'ADSYNTH_TASK_02', 'profile': 'MIXED_PROFILE'}],
            'state_limit_not_checked': 0, 'inconclusive_total': 0, 'full_model_check_counts': {'inconclusive_cut_sets_or_pairs': 0},
            'chokes_full_model_proven': 2, 'verified_chokes_total': 2, 'coverage_complete_tasks': 3,
            'per_task': [task(0, 'FOUND'), task(1, 'FOUND'), task(2, 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE')]}
    base.update(over)
    return base


def test_report_consistency_rules_catch_every_mismatch():
    check = _report_module().check_report_consistency
    assert check(_report()) == []
    assert check(_report(tasks_without_single_edge_choke=[]))                     # the reported bug
    assert check(_report(single_edge_choke_status_counts={'FOUND': 1, 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE': 1}))
    assert check(_report(state_limit_not_checked=1))
    assert check(_report(inconclusive_total=1))
    assert check(_report(chokes_full_model_proven=1))
    assert check(_report(coverage_complete_tasks=2))


def test_published_41_task_report_is_consistent():
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / 'outputs/review3/rl_goal_a_v4_verified_choke_v1/ADSYNTH_41_TASK_REPORT.json'
    if not path.is_file():
        pytest.skip('evidence report not present in this checkout')
    report = json.loads(path.read_text(encoding='utf8'))
    counts = report['single_edge_choke_status_counts']
    assert len(report['tasks_without_single_edge_choke']) == counts['NO_SINGLE_EDGE_STRUCTURAL_CHOKE']
    assert counts['FOUND'] + counts['NO_SINGLE_EDGE_STRUCTURAL_CHOKE'] == report['tasks'] == 41
    assert report['state_limit_not_checked'] == 0 and report['inconclusive_total'] == 0
    assert report['chokes_full_model_proven'] == report['verified_chokes_total']
    assert all({'scope', 'task_index', 'profile', 'entry', 'target'} <= set(x) for x in report['tasks_without_single_edge_choke'])
    assert _report_module().check_report_consistency(report) == []
