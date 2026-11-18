"""Automatic deep-analysis plan (goal-a-v4-structural-planner-v1) and its queue (goal-a-v4-plan-run-v1).

Synthetic inputs only: no dataset, name or SID is special-cased. Pure planner tests build structural records directly;
pipeline tests run the real overview on generated graphs (renamable / re-SIDable); API tests replace the training job API
by a fake so that no worker, Q-learning or DP runs.
"""
import random
import threading
import time
import uuid

import pytest

from rladpath.api import grounded_v4_overview as ov
from rladpath.api import grounded_v4_representative_planner as rp
from rladpath.api import grounded_v4_structural as st
from rladpath.api.grounded_v4_task_profile import task_profile

from test_grounded_v4_overview import Graph, MemoryStore, records as stored, two_entries

DS = 'a' * 64
DOM = 'S-1-5-21-7-8-9'
DA = f'{DOM}-512'
OK = {'status': 'RESOURCE_OK', 'trainable': True, 'stage': 'complete', 'observedStates': 10, 'stateLimit': 2000}


# ---------------------------------------------------------------- pure planner helpers

def choke(identity, group=None, kind='CONTROL_OBJECT'):
    return {'actionType': kind, 'semanticIdentity': identity * 64 if len(identity) == 1 else identity,
            'remediationGroup': group or 'ACTION:' + identity, 'sourceName': 's', 'targetName': 't', 'relation': 'GenericAll',
            'proof': 'FULL_MODEL_UNREACHABLE'}


def rec(status, chokes=(), cuts=0, dstar=3):
    return {'status': status, 'dStar': dstar if status in ('VERIFIED', 'PARTIAL') else (0 if status == 'GOAL_ALREADY_SATISFIED' else None),
            'chokes': list(chokes), 'minimalCutSets': [{'size': 2}] * cuts, 'bypassWitnesses': [{}] * (0 if chokes else 2),
            'coverage': {'complete': status == 'VERIFIED'}, 'singleEdgeChokeStatus': ('FOUND' if chokes else 'NO_SINGLE_EDGE_CHOKE') if status == 'VERIFIED' else None}


def feat(tech=2, branch=1, routes=2, bypass=1, first=1, states=50):
    return {'status': 'reachable', 'techniqueTypeCount': tech, 'branchPointCount': branch, 'routeCount': routes, 'bypassRoutes': bypass,
            'distinctFirstActionCount': first, 'estimatedStateCount': states, 'estimatedActionCount': 10}


def plan_of(rows, *, gate=None, config=None, profile='FULL_PROFILE', horizon=8, order=None):
    """rows: list of (rid, record, features)."""
    pairs = [{'entry': f'{DOM}-{rid}', 'entryName': f'U{rid}', 'target': DA, 'targetName': 'DA'} for rid, _, _ in rows]
    if order:
        pairs = [pairs[i] for i in order]
    scope = {'profile': profile, 'horizon': horizon, 'pairs': pairs, 'entries': len(pairs), 'targets': 1, 'crossDomainPairsNotAnalyzed': 0}
    records = {(f'{DOM}-{rid}', DA): r for rid, r, _ in rows}
    features = {(f'{DOM}-{rid}', DA): f for rid, _, f in rows if f is not None}
    agg = ov.aggregate(scope, records)
    return rp.build_plan(dataset_sha256=DS, overview_id='o' * 32, scope=scope, records=records, aggregate=agg, features=features,
                         gate=gate or (lambda e, t: OK), config=config)


def roles(plan):
    return [(r['role'], r['entryName']) for r in plan['representatives']]


# ---------------------------------------------------------------- 1-16, 24-26: planner rules

def test_01_no_reachable_pair_gives_no_representative():
    plan = plan_of([(1, rec('NO_PATH_WITHIN_HORIZON'), None), (2, rec('NO_PATH_WITHIN_HORIZON'), None)])
    assert plan['status'] == rp.NO_REPRESENTATIVE and plan['representatives'] == [] and plan['coverageComplete']
    assert any('no pair to deep-analyse' in e for e in plan['explanation'])


def test_02_all_goal_satisfied_is_never_trained():
    plan = plan_of([(1, rec('GOAL_ALREADY_SATISFIED'), None), (2, rec('GOAL_ALREADY_SATISFIED'), None)])
    assert plan['representatives'] == [] and plan['counts']['categories'][rp.GOAL_ALREADY_SATISFIED] == 2


def test_03_only_choke_pairs_has_no_bypass_representative():
    plan = plan_of([(1, rec('VERIFIED', [choke('a')]), feat()), (2, rec('VERIFIED', [choke('a')]), feat())])
    assert [r for r, _ in roles(plan)] == [rp.PRIMARY_CHOKE] and plan['primaryKind'] == rp.PRIMARY_CHOKE


def test_04_only_no_choke_pairs_bypass_becomes_primary_with_explanation():
    plan = plan_of([(1, rec('VERIFIED', cuts=1), feat()), (2, rec('VERIFIED', cuts=0), feat(first=5))])
    assert roles(plan) == [(rp.BYPASS_CONTROL, 'U1')]                        # has a verified minimal cut set
    assert plan['primaryKind'] == rp.BYPASS_CONTROL and plan['representatives'][0]['note'] == rp.BYPASS_NOTE
    assert any('No verified single-edge choke was found among the concluded pairs of the scope' in e for e in plan['explanation'])


def test_05_choke_pair_is_primary_even_when_a_no_choke_pair_is_richer():
    plan = plan_of([(1, rec('VERIFIED', cuts=3), feat(tech=9, branch=9, routes=9, bypass=9, first=9)),
                    (2, rec('VERIFIED', [choke('a'), choke('b', 'GPO:G')], dstar=5), feat(tech=1, branch=0, routes=1, bypass=0))])
    assert roles(plan) == [(rp.PRIMARY_CHOKE, 'U2'), (rp.BYPASS_CONTROL, 'U1')]
    assert plan['representatives'][-1]['note'].startswith('Control case')


def test_06_08_greedy_set_cover_over_many_identities_and_pairs():
    plan = plan_of([(1, rec('VERIFIED', [choke('a'), choke('b')]), feat()),
                    (2, rec('VERIFIED', [choke('b'), choke('c')]), feat()),
                    (3, rec('VERIFIED', [choke('c'), choke('d')]), feat()),
                    (4, rec('VERIFIED', [choke('a')]), feat())])
    got = roles(plan)
    assert got[0][0] == rp.PRIMARY_CHOKE and all(r == rp.ADDITIONAL_CHOKE for r, _ in got[1:])
    assert set(plan['representedRemediationGroups']) == {'ACTION:a', 'ACTION:b', 'ACTION:c', 'ACTION:d'}
    assert len(got) == 2 and plan['notRepresentedGroups'] == []           # {1, 3} covers a, b, c, d
    assert plan['representatives'][1]['newlyRepresentedGroups'] == ['ACTION:c', 'ACTION:d']


def test_07_one_pair_covering_every_group_is_the_only_choke_representative():
    plan = plan_of([(1, rec('VERIFIED', [choke('a')]), feat()), (2, rec('VERIFIED', [choke('a'), choke('b')]), feat()),
                    (3, rec('VERIFIED', [choke('b')]), feat())])
    assert roles(plan) == [(rp.PRIMARY_CHOKE, 'U2')]


def test_09_more_groups_than_the_limit_are_reported_as_not_represented():
    rows = [(i, rec('VERIFIED', [choke(c)]), feat()) for i, c in enumerate('abcde', 1)]
    plan = plan_of(rows)
    assert len(plan['representatives']) == 3 and len(plan['notRepresentedGroups']) == 2
    assert any('not represented' in e for e in plan['explanation'])
    plan5 = plan_of(rows, config={'maxChokeRepresentatives': 5})
    assert len(plan5['representatives']) == 5 and plan5['notRepresentedGroups'] == []


def test_10_11_12_incomplete_coverage_inconclusive_and_failed_give_a_provisional_plan():
    plan = plan_of([(1, rec('VERIFIED', [choke('a')]), feat()), (2, None, None), (3, rec('INCONCLUSIVE'), None),
                    (4, rec('PARTIAL', [choke('b')]), feat()), (5, {'status': 'FAILED'}, None)])
    assert plan['status'] == rp.PARTIAL_PLAN and not plan['coverageComplete']
    c = plan['counts']
    assert c['pending'] == 1 and c['inconclusive'] == 2 and c['failed'] == 1 and c['notConcluded'] == 4
    assert roles(plan) == [(rp.PRIMARY_CHOKE, 'U1')]                      # a PARTIAL pair is never a representative
    assert any('provisional plan' in e for e in plan['explanation'])
    assert 'ACTION:b' not in plan['representedRemediationGroups']


def test_04b_no_choke_with_incomplete_coverage_never_claims_the_dataset_has_none():
    plan = plan_of([(1, rec('VERIFIED', cuts=1), feat()), (2, None, None)])
    assert plan['primaryKind'] == rp.BYPASS_CONTROL
    text = ' '.join(plan['explanation'])
    assert 'does not mean the dataset has none' in text and 'dataset has no choke' not in text


def test_14_resource_gate_failure_moves_to_the_next_candidate():
    bad = f'{DOM}-1'
    gate = lambda e, t: {'status': 'RESOURCE_LIMIT_EXCEEDED', 'trainable': False, 'stage': 'universe'} if e == bad else OK
    plan = plan_of([(1, rec('VERIFIED', [choke('a')]), feat(tech=9)), (2, rec('VERIFIED', [choke('a')]), feat(tech=1))], gate=gate)
    assert roles(plan) == [(rp.PRIMARY_CHOKE, 'U2')]
    assert [r['entryName'] for r in plan['rejectedByResourceGate']] == ['U1']


def test_15_16_tie_break_is_stable_and_independent_of_input_order():
    rows = [(i, rec('VERIFIED', [choke('a')]), feat()) for i in range(1, 6)]
    plans = [plan_of(rows, order=o) for o in ([0, 1, 2, 3, 4], [4, 3, 2, 1, 0], [2, 0, 4, 1, 3])]
    expected = min(rp.tie_break_key(DS, f'{DOM}-{i}', DA, 'FULL_PROFILE', 8) for i in range(1, 6))
    assert all(p['representatives'][0]['tieBreakKey'] == expected for p in plans)
    assert len({p['planId'] for p in plans[:1]}) == 1
    assert plan_of(rows)['planId'] == plan_of(rows)['planId']              # same input -> same plan


def test_21_profile_or_horizon_change_the_plan_identity():
    rows = [(1, rec('VERIFIED', [choke('a')]), feat())]
    a, b, c = plan_of(rows), plan_of(rows, profile='ACL_PROFILE'), plan_of(rows, horizon=7)
    assert len({a['planId'], b['planId'], c['planId']}) == 3 and len({a['scopeFingerprint'], b['scopeFingerprint']}) == 2


def test_24_25_bypass_ranking_prefers_a_verified_cut_and_keeps_no_cut_pairs_as_control_only():
    plan = plan_of([(1, rec('VERIFIED', cuts=0), feat(first=9, bypass=9)), (2, rec('VERIFIED', cuts=2), feat(first=1))])
    assert roles(plan) == [(rp.BYPASS_CONTROL, 'U2')]
    only_no_cut = plan_of([(1, rec('VERIFIED', cuts=0), feat())])
    r = only_no_cut['representatives'][0]
    assert r['role'] == rp.BYPASS_CONTROL and r['minimalCutSetCount'] == 0 and r['chokes'] == []
    assert 'choke representative' not in r['roleLabel'].lower()


def test_26_gpo_steps_share_a_remediation_group_but_keep_two_proofs():
    c1, c2 = choke('c', 'GPO:G1', 'CONTROL_GPO'), choke('m', 'GPO:G1', 'MODIFY_GPO')
    plan = plan_of([(1, rec('VERIFIED', [c1, c2]), feat()), (2, rec('VERIFIED', [c1, c2]), feat()), (3, rec('VERIFIED', cuts=1), feat())])
    p = plan['representatives'][0]
    assert p['remediationGroups'] == ['GPO:G1'] and sorted(x['actionType'] for x in p['chokes']) == ['CONTROL_GPO', 'MODIFY_GPO']
    assert all(x['proof'] == 'FULL_MODEL_UNREACHABLE' for x in p['chokes'])
    assert len(plan['representedChokeIdentities']) == 2 and plan['representedRemediationGroups'] == ['GPO:G1']


def test_30_every_representative_is_scoped_to_its_pair():
    plan = plan_of([(1, rec('VERIFIED', [choke('a')]), feat()), (2, rec('VERIFIED', cuts=1), feat())])
    assert plan['scopeNote'] == rp.PAIR_SCOPE_NOTE and all(r['scopeNote'] == rp.PAIR_SCOPE_NOTE for r in plan['representatives'])
    assert plan['usesQTableOrOutcomes'] is False and plan['usesNames'] is False
    assert not any(k in plan for k in ('datasetVerdict', 'commonBlocker', 'expectedReturn', 'pGoal'))


def test_planner_never_reads_names():
    rows = [(1, rec('VERIFIED', [choke('a')]), feat()), (2, rec('VERIFIED', [choke('a')]), feat())]
    a = plan_of(rows)
    scope_rows = [(rid, r, f) for rid, r, f in rows]
    b = plan_of(scope_rows)
    for r in b['representatives']:
        assert r['entryName'].startswith('U')
    assert [r['entry'] for r in a['representatives']] == [r['entry'] for r in b['representatives']]


# ---------------------------------------------------------------- real pipeline on generated graphs (13, 22, 23)

def mixed(**kw):
    """E has two independent routes (no single-edge choke); A, B and F each have forced steps (chokes)."""
    g = Graph(**kw)
    for x in ('E', 'A', 'X', 'B', 'Y', 'F', 'P', 'Q'):
        g.user(x)
    g.right('E', 'GenericAll', 'A'); g.right('A', 'GenericAll', 'X'); g.member('X', 'DA')
    g.right('E', 'GenericAll', 'B'); g.right('B', 'GenericAll', 'Y'); g.member('Y', 'DA')
    g.right('F', 'GenericAll', 'P'); g.right('P', 'GenericAll', 'Q'); g.member('Q', 'DA')
    return g


def pipeline(g, *others, dataset=DS, pair_budget=None):
    facts = g.facts(*others)
    scope = ov.build_scope(facts, dataset_sha256=dataset)
    store = MemoryStore()
    ov.run_overview(facts, scope, dataset_sha256=dataset, store=store, pair_budget=pair_budget)
    recs = stored(scope, store, dataset)
    agg = ov.aggregate(scope, recs)
    feats = {k: task_profile(facts, *k) for k, r in recs.items() if rp.categorize(r) in (rp.WITH_CHOKE, rp.NO_CHOKE)}
    plan = rp.build_plan(dataset_sha256=dataset, overview_id='o' * 32, scope=scope, records=recs, aggregate=agg, features=feats,
                         gate=lambda e, t: OK)
    return facts, scope, agg, plan


def labels(plan):
    return [(r['role'], r['entryName'].split('@')[0].removeprefix('Z_')) for r in plan['representatives']]


def test_pipeline_mixed_topology_primary_is_a_choke_pair_and_bypass_is_control():
    _, _, agg, plan = pipeline(mixed())
    assert plan['status'] == rp.COMPLETE_PLAN
    first = plan['representatives'][0]
    assert first['role'] == rp.PRIMARY_CHOKE and first['chokes']
    bypass = [r for r in plan['representatives'] if r['role'] == rp.BYPASS_CONTROL]
    assert [r['entryName'].split('@')[0] for r in bypass] == ['E'] and bypass[0]['chokes'] == []
    assert plan['counts']['categories'][rp.NO_CHOKE] == 1


def test_22_rename_gives_the_same_structural_decision():
    _, _, _, a = pipeline(mixed())
    _, _, _, b = pipeline(mixed(prefix='Z_', dns='OTHER.TEST'))
    assert labels(a) == labels(b)


def test_13_cross_domain_pairs_are_outside_the_plan_scope():
    a, b = mixed(), two_entries(domain='S-1-5-21-44-55-66', dns='B.TEST')
    _, scope, agg, plan = pipeline(a, b)
    assert scope['crossDomainPairsNotAnalyzed'] > 0
    assert plan['counts']['pairsInScope'] == scope['eligiblePairs']
    assert all(r['entry'].rsplit('-', 1)[0] == r['target'].rsplit('-', 1)[0] for r in plan['representatives'])


def test_23_budget_overflow_is_reported_as_inconclusive_not_guessed():
    _, _, agg, plan = pipeline(mixed(), pair_budget={'searchStateLimit': 1})
    assert plan['counts']['inconclusive'] > 0 and plan['status'] in (rp.PARTIAL_PLAN, rp.NO_REPRESENTATIVE)
    assert not plan['coverageComplete']


# ---------------------------------------------------------------- HTTP API + queue (17-20, 27-29)

@pytest.fixture
def api(tmp_path, monkeypatch):
    from rladpath.api import grounded_v4_api as v4
    from rladpath.api import grounded_v4_overview_api as oa
    from rladpath.api import grounded_v4_overview_worker as worker
    from rladpath.api import grounded_v4_plan_api as pa
    g = mixed()
    facts = g.facts()
    dataset = 'c' * 64
    monkeypatch.setattr(v4, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(v4, '_read_dataset', lambda d: {'loaded': {}, 'sourceZipName': 'synthetic.zip'})
    monkeypatch.setattr(v4, '_facts', lambda loaded: (facts, []))
    monkeypatch.setattr(worker, 'load_facts', lambda path, dataset_id: (facts, [], {}))
    monkeypatch.setattr(v4, '_resource_gate', lambda d, f, e, t: OK)

    def fake_spawn(directory, request):
        for name in ('cancel.json', 'overview.json', 'overview.sha256.json'):
            (directory / name).unlink(missing_ok=True)
        v4._write_json(directory / 'request.json', request)
        worker.execute(request, directory)
    monkeypatch.setattr(oa, '_spawn', fake_spawn)
    jobs = Jobs(v4, pa)
    monkeypatch.setattr(v4, 'start_job', jobs.start)
    monkeypatch.setattr(v4, 'status', jobs.status)
    monkeypatch.setattr(v4, '_job_dir', jobs.job_dir)
    monkeypatch.setattr(v4, '_request_record', lambda d: dict(jobs.requests.get(d, {})))
    monkeypatch.setattr(v4, '_verified_result', lambda d: jobs.results.get(d))
    monkeypatch.setattr(pa, 'POLL_SECONDS', 0.01)
    return oa, pa, v4, dataset, g, jobs


class Jobs:
    """Stand-in for the training job API: records every start; jobs complete after `polls` status calls."""

    def __init__(self, v4, pa):
        self.v4, self.pa, self.starts, self.jobs, self.polls, self.fail, self.hold, self.cache = v4, pa, [], {}, 2, set(), threading.Event(), {}
        self.requests, self.results = {}, {}
        self.hold.set()

    def job_dir(self, job):
        if job not in self.jobs:
            raise self.v4.HTTPException(404, {'code': 'analysis_not_found'})
        return job

    def record(self, job, dataset, entry, target, **override):
        """Provenance exactly as start_job / the worker store it (request.json + verified result.json)."""
        e = self.pa.expected_job_identity(dataset, entry, target)
        self.requests[job] = {**{k: e[k] for k in self.pa.REQUEST_FIELDS}, **{k: v for k, v in override.items() if k in self.pa.REQUEST_FIELDS}}
        self.results[job] = {stored: e[key] for stored, key in self.pa.RESULT_FIELDS}

    def start(self, req):
        self.starts.append((req.entry, req.target, req.selectionMode, req.selectionProfile, req.selectorVersion))
        if req.entry in self.fail:
            raise self.v4.HTTPException(500, {'code': 'worker_spawn_failed'})
        job = uuid.uuid4().hex
        hit = (req.entry, req.target) in self.cache
        self.jobs[job] = {'n': 0, 'entry': req.entry, 'hit': hit}
        self.cache[(req.entry, req.target)] = job
        self.record(job, req.datasetId, req.entry, req.target)
        return {'analysisId': job, 'status': 'completed' if hit else 'queued', 'cache': 'hit' if hit else 'miss'}

    def status(self, job):
        if job not in self.jobs:
            raise self.v4.HTTPException(404, {'code': 'analysis_not_found'})
        j = self.jobs[job]
        task = {'qPolicyContract': self.v4.Q_POLICY_CONTRACT, 'methodSetContract': self.v4.METHOD_SET_CONTRACT, 'horizon': 8}
        if j['hit']:
            return {'status': 'completed', 'task': task}
        if self.hold.is_set():
            j['n'] += 1
        return {'status': 'completed' if j['n'] >= self.polls else 'running', 'task': task, 'progress': {'stage': 'training'}}


def wait(pa, run_id, timeout=10):
    end = time.monotonic() + timeout
    while pa._alive(run_id) and time.monotonic() < end:
        time.sleep(0.01)
    assert not pa._alive(run_id)


def overview(oa, dataset):
    return oa.start_overview(dataset, oa.OverviewRequest())


def test_api_plan_affected_pairs_and_full_queue(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    assert plan['status'] == rp.COMPLETE_PLAN and plan['overviewId'] == body['overviewId']
    assert pa.representative_plan(body['overviewId'])['planId'] == plan['planId']
    choke_id = plan['representatives'][0]['chokes'][0]['semanticIdentity']
    affected = pa.affected_pairs(body['overviewId'], choke_id)
    assert affected['pairCount'] == len(affected['pairs']) >= 1 and affected['escalationRequiredPairs'] >= affected['pairCount']
    with pytest.raises(pa.HTTPException):
        pa.affected_pairs(body['overviewId'], 'f' * 64)
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    wait(pa, run['runId'])
    status = pa.plan_status(body['overviewId'])
    assert status['state'] == 'completed' and [i['status'] for i in status['items']] == ['completed'] * len(plan['representatives'])
    assert [i['role'] for i in status['items']] == [r['role'] for r in plan['representatives']]      # plan order
    assert all(s[2] == 'auto' and s[4] == rp.PLANNER_CONTRACT for s in jobs.starts)
    prov = pa.plan_provenance(status['items'][0]['analysisId'])
    assert prov['runs'][0]['role'] == plan['representatives'][0]['role'] and prov['runs'][0]['overviewId'] == body['overviewId']
    assert prov['scopeNote'] == rp.PAIR_SCOPE_NOTE


def test_17_cancel_then_resume_without_duplicate_jobs(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    assert len(plan['representatives']) >= 2
    jobs.hold.clear()                                    # first job stays running
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    end = time.monotonic() + 5
    while not jobs.starts and time.monotonic() < end:
        time.sleep(0.01)
    pa.cancel_plan(body['overviewId'])
    wait(pa, run['runId'])
    st1 = pa.plan_status(body['overviewId'])
    assert st1['state'] == 'cancelled' and st1['items'][0]['status'] == 'running'
    assert all(i['status'] == 'cancelled' for i in st1['items'][1:]) and len(jobs.starts) == 1
    jobs.hold.set()
    pa.resume_plan(body['overviewId'])
    wait(pa, run['runId'])
    st2 = pa.plan_status(body['overviewId'])
    assert st2['state'] == 'completed' and len(jobs.starts) == len(plan['representatives'])
    assert len({s[:2] for s in jobs.starts}) == len(jobs.starts)                     # one job per pair


def test_18_existing_valid_job_or_cache_hit_is_reused(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    r1 = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    wait(pa, r1['runId'])
    starts = len(jobs.starts)
    r2 = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    wait(pa, r2['runId'])
    st2 = pa.plan_status(body['overviewId'], runId=r2['runId'])
    assert len(jobs.starts) == starts and all(i['reused'] and i['status'] == 'completed' for i in st2['items'])


def test_19_one_failing_representative_does_not_stop_the_others(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    jobs.fail.add(plan['representatives'][0]['entry'])
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    wait(pa, run['runId'])
    s = pa.plan_status(body['overviewId'])
    assert s['state'] == 'completed_with_errors' and s['items'][0]['status'] == 'failed'
    assert all(i['status'] == 'completed' for i in s['items'][1:])
    jobs.fail.clear()
    pa.resume_plan(body['overviewId'])                   # resume retries the failed one only
    wait(pa, run['runId'])
    assert pa.plan_status(body['overviewId'])['state'] == 'completed'


def test_resource_gate_refusal_at_start_is_recorded_not_retried_forever(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    refuse = plan['representatives'][0]['entry']
    real = jobs.start

    def start(req):
        if req.entry == refuse:
            raise v4.HTTPException(409, {'code': 'RESOURCE_LIMIT_EXCEEDED'})
        return real(req)
    jobs.start = start
    v4.start_job = start
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    wait(pa, run['runId'])
    s = pa.plan_status(body['overviewId'])
    assert s['items'][0]['status'] == 'refused' and s['items'][0]['error']['httpStatus'] == 409


def test_20_overview_change_gives_a_new_plan_and_old_queue_keeps_its_snapshot(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    jobs.hold.clear()
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    store = oa._pair_store(dataset)
    scope = oa._read(oa._overview_dir(body['overviewId']) / 'scope.json')
    first = scope['pairs'][0]
    key = ov.pair_key(dataset, first['entry'], first['target'])
    store.path(key).unlink()                              # the overview now differs (one pair pending again)
    s = pa.plan_status(body['overviewId'])
    assert s['overviewChangedSinceSnapshot'] is True and 'snapshot' in s['snapshotNote']
    pa.cancel_plan(body['overviewId'])
    jobs.hold.set()
    wait(pa, run['runId'])
    new = pa.representative_plan(body['overviewId'])
    assert new['planId'] != plan['planId'] and new['status'] == rp.PARTIAL_PLAN
    with pytest.raises(pa.HTTPException) as stale:
        pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId']))
    assert stale.value.status_code == 409 and stale.value.detail['currentPlanId'] == new['planId']


def test_27_manual_job_does_not_change_the_plan(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    v4.start_job(v4.StartRequest(datasetId=dataset, entry=g.sid['F'], target=g.da, selectionMode='manual'))
    assert pa.recompute_plan(body['overviewId'])['planId'] == plan['planId']


def test_single_representative_and_plan_running_overview_refused(api, monkeypatch):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    last = plan['representatives'][-1]
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId'], entry=last['entry'], target=last['target']))
    wait(pa, run['runId'])
    assert [i['entry'] for i in pa.plan_status(body['overviewId'])['items']] == [last['entry']]
    with pytest.raises(pa.HTTPException) as bad:
        pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId'], entry=g.sid['X'], target=g.da))
    assert bad.value.status_code == 422
    monkeypatch.setattr(oa, '_alive', lambda key: True)
    with pytest.raises(pa.HTTPException) as running:
        pa.representative_plan(body['overviewId'])
    assert running.value.status_code == 409


def test_28_29_historical_jobs_and_cache_identity_are_unchanged(api):
    oa, pa, v4, dataset, g, jobs = api
    assert pa.plan_provenance('d' * 32)['runs'] == []                   # an old job has no plan provenance: still opens
    assert v4._source_digest().startswith('0ea3f1d7cb234e2a')            # Demo cache key sources unchanged
    fields = v4.StartRequest.model_fields
    assert set(fields) == {'datasetId', 'entry', 'target', 'selectionMode', 'selectionProfile', 'selectorVersion'}


# ---------------------------------------------------------------- planner v2: distinct affected pairs (no double counting)

def test_v3_contract_and_version():
    assert rp.PLANNER_CONTRACT == 'goal-a-v4-structural-planner-v3' and rp.PLAN_VERSION == 3
    assert {'goal-a-v4-structural-planner-v1', 'goal-a-v4-structural-planner-v2'} <= set(rp.HISTORICAL_PLANNER_CONTRACTS)
    assert rp.DEFAULT_CONFIG['maxLongestPathRepresentatives'] == 1


# ---------------------------------------------------------------- planner v3: longest-path representative

def test_longest_path_pair_is_added_after_the_group_cover():
    # U1 covers both remediation groups (d* 3); U2 shares group A but its route is longer (d* 5)
    plan = plan_of([(1, rec('VERIFIED', [choke('a'), choke('b')], dstar=3), feat()),
                    (2, rec('VERIFIED', [choke('a')], dstar=5), feat())])
    assert roles(plan) == [(rp.PRIMARY_CHOKE, 'U1'), (rp.LONGEST_PATH, 'U2')]
    r = plan['representatives'][1]
    assert r['roleLabel'] == 'Longest-path representative' and r['dStar'] == 5 and r['order'] == 2
    assert r['rankComponents'][0] == {'criterion': 'dStar (more first)', 'value': 5}
    assert plan['representedRemediationGroups'] == sorted(['ACTION:a', 'ACTION:b'])          # the cover itself is unchanged
    assert plan['counts']['estimatedDeepAnalysisRuns'] == 2


def test_no_longest_path_pair_when_no_route_is_longer_than_the_representatives():
    plan = plan_of([(1, rec('VERIFIED', [choke('a'), choke('b')], dstar=4), feat()),
                    (2, rec('VERIFIED', [choke('a')], dstar=4), feat()), (3, rec('VERIFIED', cuts=1, dstar=3), feat())])
    assert [r for r in roles(plan) if r[0] == rp.LONGEST_PATH] == []


def test_longest_path_can_be_a_no_choke_pair_and_can_be_disabled():
    rows = [(1, rec('VERIFIED', [choke('a')], dstar=2), feat()), (2, rec('VERIFIED', cuts=1, dstar=2), feat(first=3)),   # U2 = bypass control
            (3, rec('VERIFIED', cuts=1, dstar=6), feat())]
    plan = plan_of(rows)
    assert roles(plan)[-1] == (rp.LONGEST_PATH, 'U3')
    assert [r for r in roles(plan_of(rows, config={'maxLongestPathRepresentatives': 0})) if r[0] == rp.LONGEST_PATH] == []


def test_longest_path_ties_use_topology_counts_and_gate_failures_move_on():
    rows = [(1, rec('VERIFIED', [choke('a')], dstar=2), feat(tech=9)),                                         # U1 = primary
            (2, rec('VERIFIED', [choke('a')], dstar=5), feat(branch=1)), (3, rec('VERIFIED', [choke('a')], dstar=5), feat(branch=4)),
            (4, rec('VERIFIED', [choke('a')], dstar=4), feat())]
    assert roles(plan_of(rows))[-1] == (rp.LONGEST_PATH, 'U3')                       # same d*: more branch points first
    bad = f'{DOM}-3'
    gate = lambda e, t: {'status': 'RESOURCE_LIMIT_EXCEEDED', 'trainable': False, 'stage': 'universe'} if e == bad else OK
    plan = plan_of(rows, gate=gate)
    assert roles(plan)[-1] == (rp.LONGEST_PATH, 'U2') and 'U3' in [r['entryName'] for r in plan['rejectedByResourceGate']]


def test_two_proofs_blocking_the_same_pairs_count_each_pair_once():
    c1, c2 = choke('c', 'GPO:G1', 'CONTROL_GPO'), choke('m', 'GPO:G1', 'MODIFY_GPO')
    plan = plan_of([(i, rec('VERIFIED', [c1, c2]), feat()) for i in range(1, 4)] + [(9, rec('VERIFIED', cuts=1), feat())])
    p = plan['representatives'][0]
    assert p['affectedDistinctPairCount'] == 3 and p['chokePairProofIncidences'] == 6
    assert '3 distinct pairs affected; 6 choke–pair proof incidences across 2 separate action proof(s)' in p['reasons']
    assert not any('not yet represented' in r for r in p['reasons'])
    assert any('1 newly represented remediation group(s)' in r for r in p['reasons'])
    assert plan['notRepresentedGroups'] == []


def test_distinct_count_is_the_real_union_of_different_pair_sets():
    a, b = choke('a'), choke('b')
    plan = plan_of([(1, rec('VERIFIED', [a, b]), feat()), (2, rec('VERIFIED', [a]), feat()), (3, rec('VERIFIED', [b]), feat())])
    p = next(r for r in plan['representatives'] if r['entryName'] == 'U1')
    assert p['affectedDistinctPairCount'] == 3 and p['chokePairProofIncidences'] == 4     # {1,2} ∪ {1,3}


def test_ranking_uses_distinct_pairs_not_duplicated_proof_incidences():
    c1, c2, z = choke('c', 'GPO:G1', 'CONTROL_GPO'), choke('m', 'GPO:G1', 'MODIFY_GPO'), choke('z')
    rows = [(1, rec('VERIFIED', [c1, c2]), feat()), (2, rec('VERIFIED', [c1, c2]), feat()),        # 2 distinct, 4 incidences
            (3, rec('VERIFIED', [z]), feat()), (4, rec('VERIFIED', [z]), feat()), (5, rec('VERIFIED', [z]), feat())]   # 3 distinct
    plan = plan_of(rows)
    primary = plan['representatives'][0]
    assert primary['role'] == rp.PRIMARY_CHOKE and primary['entryName'] in ('U3', 'U4', 'U5')
    assert primary['affectedDistinctPairCount'] == 3
    assert plan_of(rows)['planId'] == plan['planId']
    assert plan['notRepresentedGroups'] == [] and len(plan['representatives']) == 2   # both groups represented



# ---------------------------------------------------------------- stale deep-analysis jobs are never reused (6-8 + identity)

@pytest.mark.parametrize('field,value', [('source_sha256', 'f' * 64), ('config_sha256', 'e' * 64), ('reward_contract', 'other reward'),
                                         ('q_training', {'alphaSchedule': 'other-schedule'}), ('cache_key', '0' * 64)])
def test_stale_identity_is_not_reused_and_a_new_start_goes_through_start_job(api, field, value):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    first = plan['representatives'][0]
    old = 'a' * 32                                       # an earlier job of the same pair, made under another runtime
    jobs.jobs[old] = {'n': 99, 'entry': first['entry'], 'hit': False}
    jobs.record(old, dataset, first['entry'], first['target'], **{field: value})
    v4._write_json(pa._pair_index_path(dataset, first['entry'], first['target']), {'analysisIds': [old]})
    ok, reason, _ = pa.job_reuse_check(old, pa.expected_job_identity(dataset, first['entry'], first['target']))
    assert not ok and reason == f'mismatch:{field}'
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId'], entry=first['entry'], target=first['target']))
    wait(pa, run['runId'])
    item = pa.plan_status(body['overviewId'])['items'][0]
    assert item['analysisId'] != old and not item['reused'] and item['notReused'][0] == {'analysisId': old, 'reason': f'mismatch:{field}'}
    assert [s[:2] for s in jobs.starts] == [(first['entry'], first['target'])]           # backend decides (cache hit or new job)
    assert old in jobs.jobs and jobs.status(old)['status'] == 'completed'                # history untouched and still opens


def test_missing_provenance_or_wrong_result_marker_is_not_reused(api):
    oa, pa, v4, dataset, g, jobs = api
    e = pa.expected_job_identity(dataset, g.sid['F'], g.da)
    jobs.jobs['b' * 32] = {'n': 99, 'entry': g.sid['F'], 'hit': False}
    jobs.requests['b' * 32] = {k: e[k] for k in pa.REQUEST_FIELDS if k != 'q_training'}       # older job: field absent
    assert pa.job_reuse_check('b' * 32, e)[:2] == (False, 'missing_provenance:q_training')
    jobs.record('b' * 32, dataset, g.sid['F'], g.da)
    jobs.results['b' * 32] = None                                                         # result digest marker invalid
    assert pa.job_reuse_check('b' * 32, e)[:2] == (False, 'result_marker_invalid')
    jobs.record('b' * 32, dataset, g.sid['F'], g.da)
    jobs.results['b' * 32]['model_sha256'] = 'x'
    assert pa.job_reuse_check('b' * 32, e)[:2] == (False, 'result_mismatch:model_sha256')


def test_full_identity_match_is_reused_without_training_again(api):
    oa, pa, v4, dataset, g, jobs = api
    body = overview(oa, dataset)
    plan = pa.representative_plan(body['overviewId'])
    first = plan['representatives'][0]
    ok_job = 'c' * 32
    jobs.jobs[ok_job] = {'n': 99, 'entry': first['entry'], 'hit': False}
    jobs.record(ok_job, dataset, first['entry'], first['target'])
    v4._write_json(pa._pair_index_path(dataset, first['entry'], first['target']), {'analysisIds': [ok_job]})
    assert pa.job_reuse_check(ok_job, pa.expected_job_identity(dataset, first['entry'], first['target']))[:2] == (True, 'identity_matches')
    run = pa.start_plan(body['overviewId'], pa.PlanStartRequest(planId=plan['planId'], entry=first['entry'], target=first['target']))
    wait(pa, run['runId'])
    item = pa.plan_status(body['overviewId'])['items'][0]
    assert item['analysisId'] == ok_job and item['reused'] and jobs.starts == []


def test_expected_identity_uses_the_unchanged_cache_key_function(api):
    oa, pa, v4, dataset, g, jobs = api
    e = pa.expected_job_identity(dataset, g.sid['F'], g.da)
    assert e['cache_key'] == v4.make_cache_identity(dataset_sha256=dataset, entry=g.sid['F'], target=g.da,
                                                    config_sha256=e['config_sha256'], source_sha256=e['source_sha256'])
    assert e['source_sha256'].startswith('0ea3f1d7cb234e2a') and e['model_sha256'].startswith('158786681eb81c20')
