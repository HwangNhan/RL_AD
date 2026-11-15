"""Automatic dataset overview (goal-a-v4-dataset-overview-v1) and structural pair verification (goal-a-v4-structural-pair-v1).

Synthetic topologies only (no dataset, no name or SID is special-cased); every SID and name is generated from a domain
prefix, so the same structure can be renamed / re-SIDed.
"""
import json
import threading

import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.model import GpoFacts
from rladpath.api import goal_a_v4_verified_choke as vc
from rladpath.api import grounded_v4_overview as ov
from rladpath.api import grounded_v4_structural as st


# ---------------------------------------------------------------- synthetic topologies

class Graph:
    """Nodes are labels; SIDs are <domain>-<rid>; names are <PREFIX><label>@<DOMAIN>."""

    def __init__(self, domain='S-1-5-21-11-22-33', prefix='', dns='LAB.TEST'):
        self.domain, self.prefix, self.dns = domain, prefix, dns
        self.rid = 2000
        self.sid, self.types, self.member_of, self.rights, self.names = {}, {}, {}, [], {}
        self.da = self._add('DA', 'Group', rid=512)

    def _add(self, label, kind, rid=None):
        if rid is None:
            self.rid += 1
            rid = self.rid
        sid = f'{self.domain}-{rid}'
        self.sid[label], self.types[sid] = sid, kind
        self.names[sid] = f'{self.prefix}{label}@{self.dns}'
        return sid

    def user(self, label):
        return self._add(label, 'User')

    def group(self, label):
        return self._add(label, 'Group')

    def right(self, src, right, dst):
        self.rights.append((self.sid[src], right, self.sid[dst]))

    def member(self, who, group):
        self.member_of.setdefault(self.sid[who], ())
        self.member_of[self.sid[who]] += (self.sid[group],)

    def facts(self, *others):
        types, names, member_of, rights, domains = dict(self.types), dict(self.names), dict(self.member_of), list(self.rights), {self.da: self.domain}
        for g in others:
            types.update(g.types); names.update(g.names); member_of.update(g.member_of); rights += g.rights
            domains[g.da] = g.domain
        base = Facts(types=types, enabled={s: True for s, t in types.items() if t in ('User', 'Computer')}, domain_sid=domains,
                     haslaps={}, names=names, member_of=member_of, rights=tuple(rights), admin_to=(), sessions=())
        return GpoFacts(base, (), (), frozenset())


def chain(**kw):
    """E -> A -> B -> C, C is a Domain Admins member: every control step is forced."""
    g = Graph(**kw)
    for x in ('E', 'A', 'B', 'C'):
        g.user(x)
    g.right('E', 'GenericAll', 'A'); g.right('A', 'GenericAll', 'B'); g.right('B', 'GenericAll', 'C')
    g.member('C', 'DA')
    return g


def two_branches(**kw):
    """E -> A -> X and E -> B -> Y, X and Y Domain Admins members: independent routes."""
    g = Graph(**kw)
    for x in ('E', 'A', 'B', 'X', 'Y'):
        g.user(x)
    g.right('E', 'GenericAll', 'A'); g.right('A', 'GenericAll', 'X')
    g.right('E', 'GenericAll', 'B'); g.right('B', 'GenericAll', 'Y')
    g.member('X', 'DA'); g.member('Y', 'DA')
    return g


def converging(**kw):
    """E -> A or E -> B; A and B are in group G; G -> C; C is a Domain Admins member: one convergence action (G -> C)."""
    g = Graph(**kw)
    for x in ('E', 'A', 'B', 'C'):
        g.user(x)
    g.group('G')
    g.right('E', 'GenericAll', 'A'); g.right('E', 'GenericAll', 'B')
    g.member('A', 'G'); g.member('B', 'G')
    g.right('G', 'GenericAll', 'C'); g.member('C', 'DA')
    return g


def two_entries(**kw):
    """E must go through G -> C; E2's initial group OPS gives a bypass to another Domain Admins member D2."""
    g = converging(**kw)
    g.user('E2'); g.user('D2'); g.group('OPS')
    g.member('E2', 'OPS'); g.member('D2', 'DA')
    g.right('OPS', 'GenericAll', 'D2')
    return g


def pair(g, entry, facts=None):
    facts = facts or g.facts()
    return st.verify_pair(facts, g.sid[entry], g.da)


def kinds(rows):
    return sorted(r['actionType'] for r in rows)


# ---------------------------------------------------------------- per-pair structural verification

def test_single_chain_every_step_is_a_choke():
    r = pair(chain(), 'E')
    assert r['status'] == st.VERIFIED and r['dStar'] == 3
    assert kinds(r['chokes']) == ['CONTROL_OBJECT'] * 3 and r['singleEdgeChokeStatus'] == 'FOUND'
    assert r['minimalCutSets'] == []                     # every pair of forced steps contains a single choke: not minimal
    assert r['coverage']['complete'] and r['coverage']['singleEdgeSearch'] == 'COMPLETE'
    assert all(c['proof'] == vc.FULL_MODEL_UNREACHABLE for c in r['chokes'])


def test_two_independent_branches_have_no_single_choke_but_minimal_cuts():
    r = pair(two_branches(), 'E')
    assert r['status'] == st.VERIFIED and r['chokes'] == []
    assert r['singleEdgeChokeStatus'] == 'NO_SINGLE_EDGE_CHOKE'
    assert len(r['bypassWitnesses']) == 2                # each blocked witness step has a replayed bypass
    assert all(b['proof'] == vc.FULL_MODEL_WITNESS_REPLAYED for b in r['bypassWitnesses'])
    assert len(r['minimalCutSets']) >= 1 and all(c['size'] == 2 and c['minimal'] for c in r['minimalCutSets'])


def test_converging_branches_share_one_choke():
    r = pair(converging(), 'E')
    assert r['status'] == st.VERIFIED
    assert kinds(r['chokes']) == ['CONTROL_OBJECT']
    assert r['chokes'][0]['sourceName'].startswith('G@') and r['chokes'][0]['targetName'].startswith('C@')
    assert len(r['minimalCutSets']) == 1                   # {E -> A, E -> B}


def test_two_entries_keep_separate_verdicts():
    g = two_entries()
    via, bypass = pair(g, 'E'), pair(g, 'E2')
    assert kinds(via['chokes']) == ['CONTROL_OBJECT'] and via['chokes'][0]['sourceName'].startswith('G@')
    assert bypass['dStar'] == 1 and len(bypass['chokes']) == 1 and bypass['chokes'][0]['sourceName'].startswith('OPS@')
    assert bypass['chokes'][0]['semanticIdentity'] != via['chokes'][0]['semanticIdentity']


def test_rename_and_resid_give_logically_equal_results():
    a = pair(two_entries(), 'E')
    b = pair(two_entries(domain='S-1-5-21-99-98-97', prefix='zz_', dns='OTHER.CORP'), 'E')
    def logic(r):
        return (r['status'], r['dStar'], kinds(r['chokes']), len(r['minimalCutSets']), r['coverage']['complete'])
    assert logic(a) == logic(b)


def test_entry_already_at_goal():
    g = chain()
    g.member('E', 'DA')
    r = pair(g, 'E')
    assert r['status'] == st.GOAL_SATISFIED and r['dStar'] == 0 and r['chokes'] == []


def test_no_path_within_horizon():
    g = chain()
    g.user('LONE')
    r = pair(g, 'LONE')
    assert r['status'] == st.NO_PATH and r['reasonCode'] == 'search_completed_without_witness'


def test_long_chain_beyond_horizon_is_no_path_not_secure_claim():
    g = Graph()
    labels = [f'N{i}' for i in range(10)]
    for x in labels:
        g.user(x)
    for a, b in zip(labels, labels[1:]):
        g.right(a, 'GenericAll', b)
    g.member(labels[-1], 'DA')                             # d* = 9 > H = 8
    r = pair(g, 'N0')
    assert r['status'] == st.NO_PATH                       # bounded search finished without a witness of length <= 8


def test_cycle_and_nested_membership():
    g = converging()
    g.group('G1'); g.group('G2')
    g.member('G1', 'G2'); g.member('G2', 'G1')             # membership cycle
    g.member('A', 'G1')
    g.right('G2', 'GenericAll', 'B')
    g.right('B', 'GenericAll', 'A')                        # rights cycle
    r = pair(g, 'E')
    assert r['status'] == st.VERIFIED and r['coverage']['complete']


def test_witness_restricted_search_matches_the_locked_exhaustive_verifier():
    """Equivalence with goal-a-v4-verified-choke-v1 (exhaustive over the action registry, no policies)."""
    for g, entry in ((two_branches(), 'E'), (converging(), 'E'), (two_entries(), 'E2'), (chain(), 'E')):
        facts = g.facts()
        ctx = vc.build_context(facts, g.sid[entry], g.da, dataset_sha256='0' * 64, profile='FULL_PROFILE', manifest_seed=20261104)
        ref = vc.verify_task(ctx, occupancy={}, remediation_sets={})
        mine = st.verify_pair(facts, g.sid[entry], g.da)
        assert sorted(c['edgeKey'] for c in ref['verifiedStructuralChokes']) == sorted(c['edgeKey'] for c in mine['chokes'])
        assert sorted(sorted(c['edgeKeys']) for c in ref['verifiedMinimalCutSets'] if c['size'] == 2) == \
            sorted(sorted(e['edgeKey'] for e in c['edges']) for c in mine['minimalCutSets'])
        assert mine['coverage']['candidateRegistry']['eligibleCandidates'] == ref['coverage']['eligible']


def test_state_budget_gives_inconclusive_not_no_path():
    r = st.verify_pair(two_branches().facts(), two_branches().sid['E'], two_branches().da, budget={'searchStateLimit': 1})
    assert r['status'] == st.INCONCLUSIVE and r['reasonCode'] == 'state_limit_exceeded'


def test_counterfactual_budget_gives_partial():
    g = two_branches()
    r = st.verify_pair(g.facts(), g.sid['E'], g.da, budget={'maxCounterfactuals': 1})
    assert r['status'] == st.PARTIAL and not r['coverage']['complete']
    assert r['coverage']['stopReason'] == 'counterfactual_budget_exhausted'


def test_structural_path_never_trains_or_solves(monkeypatch):
    from rladpath.env.goal_a_v3 import exact, training
    def forbidden(*a, **k):
        raise AssertionError('structural overview must not run DP or training')
    monkeypatch.setattr(exact, 'solve', forbidden)
    monkeypatch.setattr(training, 'train', forbidden)
    g = two_entries()
    store = MemoryStore()
    scope = ov.build_scope(g.facts(), dataset_sha256='a' * 64)
    run = ov.run_overview(g.facts(), scope, dataset_sha256='a' * 64, store=store)
    assert run['computed'] == scope['eligiblePairs']


# ---------------------------------------------------------------- scope, ordering, run, aggregation

class MemoryStore:
    def __init__(self):
        self.data, self.puts = {}, []

    def get(self, key):
        return self.data.get(key)

    def put(self, key, record):
        self.puts.append(key)
        self.data[key] = {**json.loads(json.dumps(record)), 'pairKey': key}


def records(scope, store, dataset='a' * 64):
    return {(p['entry'], p['target']): store.get(ov.pair_key(dataset, p['entry'], p['target'])) for p in scope['pairs']}


def run_all(g, *facts_extra, dataset='a' * 64, **kw):
    facts = g.facts(*facts_extra)
    scope = ov.build_scope(facts, dataset_sha256=dataset)
    store = MemoryStore()
    run = ov.run_overview(facts, scope, dataset_sha256=dataset, store=store, **kw)
    agg = ov.aggregate(scope, records(scope, store, dataset))
    return scope, store, run, agg


def test_scope_keeps_every_account_without_name_based_exclusion():
    g = two_entries()
    g.user('SH.COLLECTOR'); g.user('svc_backup'); g.user('admin')
    scope = ov.build_scope(g.facts(), dataset_sha256='a' * 64)
    names = {p['entryName'].split('@')[0] for p in scope['pairs']}
    assert {'SH.COLLECTOR', 'svc_backup', 'admin', 'E', 'E2'} <= names
    assert scope['userScopeApplied'] is False


def test_user_scope_restricts_and_is_recorded():
    g = two_entries()
    scope = ov.build_scope(g.facts(), dataset_sha256='a' * 64, user_scope={'entryIds': [g.sid['E']]})
    assert [p['entry'] for p in scope['pairs']] == [g.sid['E']]
    assert scope['userScopeApplied'] and scope['excludedEntriesByReason']['outside_user_scope'] >= 1


def test_multi_domain_pairs_stay_same_domain_and_cross_domain_is_counted():
    a, b = two_entries(), chain(domain='S-1-5-21-44-55-66', dns='B.TEST')
    scope = ov.build_scope(a.facts(b), dataset_sha256='a' * 64)
    assert scope['targets'] == 2 and len(scope['domains']) == 2
    assert all(p['entry'].rsplit('-', 1)[0] == p['target'].rsplit('-', 1)[0] for p in scope['pairs'])
    assert scope['crossDomainPairsNotAnalyzed'] > 0
    assert {p['target'] for p in scope['pairs'][:2]} == {a.da, b.da}      # round robin over targets


def test_no_valid_target_gives_empty_scope_not_crash():
    g = Graph()
    g.user('E')
    facts = g.facts()
    base = facts.base
    facts = GpoFacts(Facts(types={k: v for k, v in base.types.items() if v != 'Group'}, enabled=base.enabled, domain_sid={},
                           haslaps={}, names=base.names, member_of={}, rights=(), admin_to=(), sessions=()), (), (), frozenset())
    scope = ov.build_scope(facts, dataset_sha256='a' * 64)
    agg = ov.aggregate(scope, {})
    assert scope['eligiblePairs'] == 0 and agg['coverage']['complete'] is False


def test_order_is_deterministic_and_outcome_independent():
    g = two_entries()
    s1 = ov.build_scope(g.facts(), dataset_sha256='a' * 64)
    s2 = ov.build_scope(g.facts(), dataset_sha256='a' * 64)
    assert s1['pairs'] == s2['pairs'] and s1['orderRule'] == ov.ORDER_RULE


def test_aggregate_complete_reports_per_pair_and_common_blockers():
    scope, store, run, agg = run_all(two_entries())
    c = agg['counts']
    assert agg['coverage']['complete'] and ov.run_state(run, agg) == ov.COMPLETED
    assert c['eligiblePairs'] == scope['eligiblePairs'] and c['notSurveyedPairs'] == 0
    assert c['goalAlreadySatisfied'] == 2                   # C and D2 are Domain Admins members
    assert c['reachableWithinH'] + c['noPathWithinH'] + c['goalAlreadySatisfied'] == c['eligiblePairs']
    # E, A, B need G -> C; E2 uses its own group right: no action blocks every pair that needs escalation
    assert all(g['scopeClaim'] == 'PER_PAIR_CHOKE' for g in agg['chokes'])
    shared = [g for g in agg['chokes'] if g['sourceName'].startswith('G@')]
    assert len(shared) == 1 and shared[0]['pairCount'] == 3


def test_common_blocker_only_with_full_coverage():
    scope, store, run, agg = run_all(converging())          # every escalation pair goes through G -> C
    shared = [x for x in agg['chokes'] if x['sourceName'].startswith('G@')]
    assert shared and shared[0]['scopeClaim'] == 'COMMON_BLOCKER_IN_SCOPE' and agg['coverage']['complete']
    # the same data with one escalation pair left pending: no common claim
    partial = dict(records(scope, store))
    escalation = [k for k, v in partial.items() if v['status'] == st.VERIFIED]
    partial[escalation[0]] = None
    agg2 = ov.aggregate(scope, partial)
    assert not agg2['coverage']['complete']
    assert all(x['scopeClaim'] != 'COMMON_BLOCKER_IN_SCOPE' for x in agg2['chokes'])
    assert any(x['scopeClaim'] == 'BLOCKS_ALL_CHECKED_PAIRS' for x in agg2['chokes'])


def test_run_budget_leaves_pending_pairs_and_state_partial():
    scope, store, run, agg = run_all(two_entries(), run_budget={'maxPairs': 1})
    assert run['stopReason'] == 'run_budget_exhausted'
    assert agg['counts']['notSurveyedPairs'] == scope['eligiblePairs'] - 1
    assert ov.run_state(run, agg) == ov.PARTIAL


def test_cancel_then_resume_neither_loses_nor_duplicates():
    g = two_entries()
    facts = g.facts()
    scope = ov.build_scope(facts, dataset_sha256='a' * 64)
    store = MemoryStore()
    calls = []
    def verify(*a, **k):
        calls.append(a[1])
        return st.verify_pair(*a, **k)
    stop = threading.Event()
    def cancel():
        return len(store.puts) >= 2 or stop.is_set()
    run1 = ov.run_overview(facts, scope, dataset_sha256='a' * 64, store=store, cancel=cancel, verify=verify)
    assert run1['stopReason'] == ov.CANCELLED and len(store.puts) == 2
    run2 = ov.run_overview(facts, scope, dataset_sha256='a' * 64, store=store, verify=verify)
    assert run2['reused'] == 2 and run2['computed'] == scope['eligiblePairs'] - 2
    assert len(store.puts) == len(set(store.puts)) == scope['eligiblePairs']
    assert len(calls) == scope['eligiblePairs']


def test_one_failing_pair_is_isolated():
    g = two_entries()
    facts = g.facts()
    scope = ov.build_scope(facts, dataset_sha256='a' * 64)
    bad = scope['pairs'][0]['entry']
    def verify(f, entry, target, **k):
        if entry == bad:
            raise RuntimeError('boom')
        return st.verify_pair(f, entry, target, **k)
    store = MemoryStore()
    run = ov.run_overview(facts, scope, dataset_sha256='a' * 64, store=store, verify=verify)
    agg = ov.aggregate(scope, records(scope, store))
    assert agg['counts']['failedPairs'] == 1 and agg['counts']['surveyedPairs'] == scope['eligiblePairs']
    assert ov.run_state(run, agg) == ov.PARTIAL
    # a failed pair is retried on resume
    run2 = ov.run_overview(facts, scope, dataset_sha256='a' * 64, store=store)
    assert run2['computed'] == 1 and ov.aggregate(scope, records(scope, store))['coverage']['complete']


def test_cache_identity_separates_scope_profile_model_and_budget(monkeypatch):
    g = two_entries()
    scope = ov.build_scope(g.facts(), dataset_sha256='a' * 64)
    narrow = ov.build_scope(g.facts(), dataset_sha256='a' * 64, user_scope={'entryIds': [g.sid['E']]})
    k = lambda s, b=st.DEFAULT_BUDGET, r=ov.DEFAULT_RUN_BUDGET, d='a' * 64: ov.overview_key(dataset_sha256=d, scope=s, budget=b, run_budget=r)
    assert len({k(scope), k(narrow), k(scope, d='b' * 64), k(scope, b={**st.DEFAULT_BUDGET, 'maxSeconds': 1}),
                k(scope, r={'maxPairs': 1, 'maxSeconds': 5})}) == 5
    p = ov.pair_key('a' * 64, g.sid['E'], g.da)
    assert p != ov.pair_key('a' * 64, g.sid['E'], g.da, profile='ACL_PROFILE') != ov.pair_key('b' * 64, g.sid['E'], g.da)
    monkeypatch.setattr(ov, 'model_digest', lambda: 'other-model')
    assert ov.pair_key('a' * 64, g.sid['E'], g.da) != p


def test_low_budget_result_does_not_block_a_higher_budget_run():
    low = {'structuralContract': st.STRUCTURAL_CONTRACT, 'status': st.PARTIAL, 'budget': {**st.DEFAULT_BUDGET, 'maxSeconds': 1}}
    assert not st.reusable(low, st.DEFAULT_BUDGET)
    assert st.reusable(low, {**st.DEFAULT_BUDGET, 'maxSeconds': 1})
    assert st.reusable({**low, 'status': st.VERIFIED}, {**st.DEFAULT_BUDGET, 'maxSeconds': 600})
    assert not st.reusable({**low, 'structuralContract': 'old'}, st.DEFAULT_BUDGET)


def test_gpo_steps_share_one_remediation_group():
    control = {'type': 'CONTROL_GPO', 'source': 'S-1', 'target': 'GPO-1', 'capability': 'GenericWrite'}
    modify = {'type': 'MODIFY_GPO', 'source': 'GPO-1', 'target': 'GPO-1', 'capability': 'RestrictedGroups'}
    assert st.remediation_group(control) == st.remediation_group(modify) == 'GPO:GPO-1'
    assert st.semantic_identity(control) != st.semantic_identity(modify)
    k1 = {'type': 'KERBEROAST', 'source': 'S-A', 'target': 'SVC'}
    k2 = {'type': 'KERBEROAST', 'source': 'S-B', 'target': 'SVC'}
    assert st.semantic_identity({**k1, 'id': 'x'}) == st.semantic_identity({**k1, 'id': 'y'})
    assert st.semantic_identity(k1) != st.semantic_identity(k2)


# ---------------------------------------------------------------- HTTP API (endpoint functions; worker run in-process)

@pytest.fixture
def api(tmp_path, monkeypatch):
    from rladpath.api import grounded_v4_api as v4
    from rladpath.api import grounded_v4_overview_api as oa
    from rladpath.api import grounded_v4_overview_worker as worker
    g = two_entries()
    facts = g.facts()
    dataset = 'c' * 64

    def read_dataset(d):
        if d != dataset:
            raise oa.HTTPException(404, {'code': 'dataset_not_found'})
        return {'loaded': {}, 'sourceZipName': 'synthetic.zip'}
    monkeypatch.setattr(v4, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(v4, '_read_dataset', read_dataset)
    monkeypatch.setattr(v4, '_facts', lambda loaded: (facts, []))
    monkeypatch.setattr(worker, 'load_facts', lambda path, dataset_id: (facts, [], {}))
    spawned = []

    def fake_spawn(directory, request):
        spawned.append(directory.name)
        for name in ('cancel.json', 'overview.json', 'overview.sha256.json'):
            (directory / name).unlink(missing_ok=True)
        v4._write_json(directory / 'request.json', request)
        worker.execute(request, directory)
    monkeypatch.setattr(oa, '_spawn', fake_spawn)
    return oa, dataset, g, spawned


def test_api_overview_complete_attach_and_pair_detail(api):
    oa, dataset, g, spawned = api
    body = oa.start_overview(dataset, oa.OverviewRequest())
    assert body['state'] == ov.COMPLETED and body['trainingStarted'] is False and body['usesQTableOrOutcomes'] is False
    assert body['aggregate']['coverage']['complete'] and len(spawned) == 1
    again = oa.start_overview(dataset, oa.OverviewRequest())
    assert again['attached'] is True and len(spawned) == 1              # no second worker for the same request
    detail = oa.overview_pair(body['overviewId'], g.sid['E'], g.da)
    assert detail['status'] == st.VERIFIED and detail['chokes'][0]['sourceName'].startswith('G@')
    listed = oa.list_overviews(dataset)['overviews']
    assert [r['overviewId'] for r in listed] == [body['overviewId']]
    with pytest.raises(oa.HTTPException) as missing:
        oa.get_overview('f' * 64)
    assert missing.value.status_code == 404
    with pytest.raises(oa.HTTPException) as outside:
        oa.overview_pair(body['overviewId'], 'S-1-5-21-0-0-0-1', g.da)
    assert outside.value.status_code == 404


def test_api_partial_then_resume_completes(api):
    oa, dataset, g, spawned = api
    body = oa.start_overview(dataset, oa.OverviewRequest(maxPairs=2))
    assert body['state'] == ov.PARTIAL and body['aggregate']['counts']['notSurveyedPairs'] > 0
    assert body['aggregate']['coverage']['complete'] is False
    rounds = 0
    while body['state'] == ov.PARTIAL and rounds < 20:        # each resume processes the next chunk, never a stored pair
        body = oa.resume_overview(body['overviewId'])
        rounds += 1
    assert body['state'] == ov.COMPLETED and body['aggregate']['coverage']['complete']


def test_api_scope_by_user_and_invalid_scope(api):
    oa, dataset, g, _ = api
    body = oa.start_overview(dataset, oa.OverviewRequest(entryIds=[g.sid['E2']]))
    assert body['aggregate']['counts']['eligiblePairs'] == 1 and body['userScope'] == {'entryIds': [g.sid['E2']]}
    with pytest.raises(oa.HTTPException) as bad:
        oa.start_overview(dataset, oa.OverviewRequest(entryTypes=['Group']))
    assert bad.value.status_code == 422


def test_api_running_state_and_busy(api, monkeypatch):
    oa, dataset, g, spawned = api
    body = oa.start_overview(dataset, oa.OverviewRequest())
    directory = next((oa._root() / 'overviews' / dataset[:16]).iterdir())
    (directory / 'overview.json').unlink(); (directory / 'overview.sha256.json').unlink()
    monkeypatch.setattr(oa, '_alive', lambda key: True)
    running = oa.get_overview(body['overviewId'])
    assert running['state'] in (ov.RUNNING, ov.QUEUED) and running['aggregate'] is not None
    monkeypatch.setattr(oa, '_alive', lambda key: key == 'x' * 64)
    monkeypatch.setattr(oa, '_ACTIVE', {'x' * 64: None})
    with pytest.raises(oa.HTTPException) as busy:
        oa.start_overview(dataset, oa.OverviewRequest(maxPairs=3))
    assert busy.value.status_code == 429


def test_api_unverified_or_missing_final_is_never_completed(api):
    oa, dataset, g, spawned = api
    body = oa.start_overview(dataset, oa.OverviewRequest())
    directory = next((oa._root() / 'overviews' / dataset[:16]).iterdir())
    (directory / 'overview.sha256.json').unlink()           # unverified final result
    state = oa.get_overview(body['overviewId'])
    assert state['state'] == ov.PARTIAL and state['stopReason'] == 'interrupted'
