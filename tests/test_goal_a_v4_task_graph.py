"""Contract grounded-v4-task-graph-v1: the full task graph comes from the analysis' verified snapshot + rebuilt registry.
Synthetic fixtures only (tests/goal_a_v4_choke_fixtures.py, tests/goal_a_v4_membership_fixtures.py)."""
import json

import pytest

from rladpath.api import grounded_v4_task_graph as tg
from rladpath.api.grounded_v4_demo_analysis import DEMO_CONTRACT_VERSION
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.mdp import build_research_task
from rladpath.env.goal_a_v4.model import GpoFacts
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
import goal_a_v4_choke_fixtures as fx
import goal_a_v4_membership_fixtures as mf

DS = 'e' * 64


def job(facts, entry=fx.E, target=fx.T):
    task = build_research_task(facts, entry, target, dataset_sha256=DS, profile=FULL_PROFILE, manifest_seed=7)
    return json.loads(json.dumps({'status': 'complete', 'horizon': 8, 'demo_contract_version': DEMO_CONTRACT_VERSION,
                                  'manifest_seed': 7, 'manifest_sha256': task['manifest']['sha256'],
                                  'witness': list(task['witness']), 'actions': task['actions']}))


def graph(facts, result=None, entry=fx.E, target=fx.T):
    return tg.build_task_graph(facts, {}, result if result is not None else job(facts, entry, target), entry, target, DS)


def pairs(g):
    return {(e['sourceSid'], e['targetSid']) for e in g['supportingEdges']}


def kinds(g):
    return sorted(e['actionType'] for e in g['edges'])


def test_A_converging_branches_keep_every_action_and_the_memberships_that_join_them():
    g = graph(fx.shared_suffix())
    assert g['provenanceStatus'] == 'complete'
    assert kinds(g) == ['ADMIN_ACCESS', 'CONTROL_OBJECT', 'CONTROL_OBJECT', 'SESSION_CREDENTIAL_ACCESS']
    assert {(fx.A1, fx.G), (fx.A2, fx.G), (fx.DA, fx.T)} <= pairs(g)
    assert g['counts']['modeledActions'] == 4 and g['counts']['supportingRelations'] == len(g['supportingEdges'])


def test_A_the_graph_is_wider_than_the_single_witness():
    facts = fx.shared_suffix()
    r = job(facts)
    assert {e['id'] for e in graph(facts, r)['edges']} > set(r['witness'])


def test_B_independent_routes_are_both_present():
    g = graph(fx.parallel_disjoint())
    assert len(g['edges']) == 6
    assert {(fx.A1, fx.G1), (fx.A2, fx.G2), (fx.DA1, fx.T), (fx.DA2, fx.T)} <= pairs(g)
    assert g['counts']['verifiedChokes'] == 0


def test_D_nested_membership_emits_each_direct_link_and_no_shortcut():
    g = graph(mf.nested(), entry=mf.ENTRY, target=mf.T)
    assert {(mf.SVC, mf.G2), (mf.G2, mf.G), (mf.DA, mf.T)} <= pairs(g)
    assert (mf.SVC, mf.G) not in pairs(g)


def test_E_membership_created_by_add_member_is_tagged_with_its_producer():
    g = graph(fx.add_member_route())
    added = [e for e in g['supportingEdges'] if e['origin'] == 'state_added']
    producer = {e['id'] for e in g['edges'] if e['actionType'] == 'ADD_MEMBER'}
    assert added and all(set(e['producerActionIds']) <= producer and e['producerActionIds'] for e in added)
    assert (fx.E, fx.G) in {(e['sourceSid'], e['targetSid']) for e in added}
    assert all(e['origin'] == 'snapshot' for e in g['supportingEdges'] if e not in added)


def test_F_cycles_terminate_without_duplicates():
    g = graph(fx.cyclic())
    ids = [e['id'] for e in g['edges']] + [e['id'] for e in g['supportingEdges']]
    assert len(ids) == len(set(ids))


def test_G_stop_is_never_an_edge_and_memberof_is_never_an_action():
    g = graph(fx.shared_suffix())
    assert STOP_ACTION_ID not in {e['id'] for e in g['edges']}
    assert all(e['isAction'] and e['edgeClass'] == 'modeled_action' for e in g['edges'])
    assert all(not e['isAction'] and e['edgeClass'] == 'supporting_relation' and e['relation'] == 'MemberOf' for e in g['supportingEdges'])


def test_H_many_routes_are_returned_in_full():
    d = 'S-1-5-21-4-4-4'
    entry, target = d + '-1000', d + '-512'
    users = [f'{d}-{2000 + i}' for i in range(60)]
    types = {entry: 'User', target: 'Group', **{u: 'User' for u in users}}
    base = Facts(types=types, enabled={k: True for k, t in types.items() if t == 'User'}, domain_sid={target: d}, haslaps={},
                 names={}, member_of={u: (target,) for u in users}, rights=tuple((entry, 'GenericAll', u) for u in users),
                 admin_to=(), sessions=())
    facts = GpoFacts(base, (), (), frozenset())
    g = graph(facts, entry=entry, target=target)
    assert g['counts']['modeledActions'] == len(g['edges']) == len(job(facts, entry, target)['actions']) == 60
    assert g['counts']['supportingRelations'] == 60


def test_I_cache_key_covers_dataset_task_horizon_model_and_contract():
    base = dict(dataset_sha256=DS, task_identity={'entry': fx.E}, horizon=8, model_digest='m', contract=tg.GRAPH_CONTRACT)
    k = tg.graph_cache_key(**base)
    assert k == tg.graph_cache_key(**base)
    for change in ({'dataset_sha256': 'f' * 64}, {'task_identity': {'entry': fx.A1}}, {'horizon': 4}, {'model_digest': 'n'},
                   {'contract': 'grounded-v4-graph-membership-v1'}):
        assert k != tg.graph_cache_key(**{**base, **change})


def test_fail_closed_when_stored_actions_differ_from_the_registry():
    facts = fx.shared_suffix()
    r = job(facts)
    r['actions'] = {a: r['actions'][a] for a in r['witness']}
    g = graph(facts, r)
    assert g['provenanceStatus'] == tg.UNAVAILABLE and g['edges'] == [] and g['reason'] == 'stored_actions_differ_from_registry'


def test_fail_closed_when_the_manifest_differs_or_the_snapshot_is_missing():
    facts = fx.shared_suffix()
    r = job(facts)
    r['manifest_sha256'] = '0' * 64
    assert graph(facts, r)['reason'] == 'manifest_differs_from_registry'
    missing = tg.build_task_graph(None, {}, job(facts), fx.E, fx.T, DS)
    assert missing['provenanceStatus'] == tg.UNAVAILABLE and missing['reason'] == 'snapshot_unavailable'


# ---------------------------------------------------------------- API endpoint wiring (contract before/after)
def _store_job(tmp_path, monkeypatch, facts, result):
    from rladpath.api import grounded_v4_api as api
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(api, '_facts', lambda loaded: (facts, []))
    api._dataset_labels.cache_clear()
    job = 'f' * 32
    folder = tmp_path / 'jobs' / job
    api._write_json(folder / 'request.json', {'dataset_id': DS, 'entry': fx.E, 'target': fx.T, 'horizon': 8,
                                              'demo_contract_version': DEMO_CONTRACT_VERSION, 'started': '2026-11-09T00:00:00+00:00'})
    api._write_json(folder / 'result.json', result)
    api._write_json(folder / 'result.sha256.json', {'sha256': api._object_digest(result)})
    api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'hit'})
    return api, job


def test_endpoint_serves_the_rebuilt_task_graph_with_every_branch(tmp_path, monkeypatch):
    facts = fx.shared_suffix()
    api, job_id = _store_job(tmp_path, monkeypatch, facts, job(facts))
    g = api.graph(job_id)
    assert g['graphSchemaVersion'] == tg.GRAPH_CONTRACT and g['taskGraph']['provenanceStatus'] == 'complete'
    assert g['taskGraph']['cacheKey'] and g['taskGraph']['taskIdentity']['horizon'] == 8
    assert len(g['edges']) == g['taskGraph']['counts']['modeledActions'] == 4
    rel = {(e['source'], e['target']) for e in g['contextEdges']}
    assert {(fx.A1, fx.G), (fx.A2, fx.G), (fx.DA, fx.T)} <= rel                # both branches, not only the witness chain
    assert g['taskGraph']['counts']['supportingRelations'] == len(g['contextEdges'])
    assert all(e['isAction'] is False and e['edgeClass'] == 'supporting_relation' for e in g['contextEdges'])
    assert all(e['isAction'] is True and 'modeled_action' in e['roles'] for e in g['edges'])


def test_endpoint_fails_closed_without_any_fallback_graph(tmp_path, monkeypatch):
    facts = fx.shared_suffix()
    r = job(facts)
    r['actions'] = {a: r['actions'][a] for a in r['witness']}
    api, j = _store_job(tmp_path, monkeypatch, facts, r)
    g = api.graph(j)
    assert g['graphUnavailable'] is True and g['provenanceStatus'] == tg.UNAVAILABLE
    assert g['taskGraph']['reason'] == 'stored_actions_differ_from_registry'
    assert g['nodes'] == [] and g['edges'] == [] and g['contextEdges'] == [] and g['overlays']['witness'] == []


def test_exports_carry_the_graph_contract_and_its_provenance_status(tmp_path, monkeypatch):
    facts = fx.shared_suffix()
    api, j = _store_job(tmp_path, monkeypatch, facts, job(facts))
    body = api.export(j, 'json')
    assert body['graph_contract'] == tg.GRAPH_CONTRACT and body['graph_provenance_status'] == 'complete'
    assert body['graph_modeled_actions'] == 4 and body['graph_cache_key']
    csv_text = api.export(j, 'csv').body.decode()
    header, first = csv_text.splitlines()[:2]
    assert 'graph_contract' in header.split(',') and tg.GRAPH_CONTRACT in first and ',complete,' in first
    assert 'grounded-v4-task-graph-v1' in api.export(j, 'md').body.decode()
    broken = job(facts)
    broken['actions'] = {a: broken['actions'][a] for a in broken['witness']}
    api2, j2 = _store_job(tmp_path / 'b', monkeypatch, facts, broken)
    assert api2.export(j2, 'json')['graph_provenance_status'] == tg.UNAVAILABLE
