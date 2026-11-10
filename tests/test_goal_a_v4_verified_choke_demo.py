"""Verified-choke contract inside the fixed-H8 demo: worker result, cache fail-closed, graph overlays, exports and
historical jobs. Synthetic topology only (tests/goal_a_v4_choke_fixtures.py); tiny episode counts; no real store write."""
import json

import pytest
from fastapi import HTTPException

from rladpath.api import goal_a_v4_verified_choke as vc
from rladpath.api import grounded_v4_api as api
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.env.goal_a_v3 import training
import goal_a_v4_choke_fixtures as fx

HP = {'alpha': 0.5, 'gamma': 1.0, 'alpha_schedule': 'visit', 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}


def run(facts, **kw):
    return demo.analyze_demo(facts, fx.E, fx.T, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP, episodes=60, **kw)


@pytest.fixture(scope='module')
def shared():
    return run(fx.shared_suffix())


def test_demo_result_carries_the_verification_for_all_five_methods(shared):
    v = shared['choke_verification']
    assert shared['verification_contract'] == v['verificationContract'] == vc.VERIFICATION_CONTRACT and v['horizon'] == 8
    assert v['status'] == 'VERIFIED' and v['coverage']['complete'] is True
    kinds = sorted(r['actionType'] for r in v['verifiedStructuralChokes'])
    assert kinds == ['ADMIN_ACCESS', 'SESSION_CREDENTIAL_ACCESS']
    assert set(v['policyHotspotsByMethod']) == set(demo.METHOD_KEYS)
    assert [r['method'] for r in v['remediationSets']] == [m for m in demo.METHOD_KEYS if m in shared['remediation']]
    for row in v['remediationSets']:                                     # same proposals as the analysed remediation
        assert row['blockedEdgeIds'] == shared['remediation'][row['method']]['removed']
    assert v['baseline']['value'] == pytest.approx(shared['metrics']['dp']['return'], abs=1e-9)


def test_verification_changes_no_analysed_number_action_or_q_table(shared):
    plain = run(fx.shared_suffix(), verify_chokes=False)
    without = {k: v for k, v in shared.items() if k not in ('choke_verification', 'verification_contract')}
    assert without == plain
    assert training.train.__name__ == 'train'                            # the observer is removed after the run


def test_hotspot_classification_always_comes_from_the_counterfactual(shared):
    v = shared['choke_verification']
    by_id = {r['actionId']: r for r in v['edges']}
    for rows in v['policyHotspotsByMethod'].values():
        for h in rows:
            assert h['verificationClassification'] == by_id[h['actionId']]['classification']
            if h['verificationClassification'] == vc.VERIFIED:
                assert by_id[h['actionId']]['reachableAfter'] is False


def _store(tmp_path, monkeypatch, result, facts):
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {'synthetic': True}})
    monkeypatch.setattr(api, '_facts', lambda loaded: (facts, []))
    api._dataset_labels.cache_clear()
    job = 'b' * 32
    folder = tmp_path / 'jobs' / job
    api._write_json(folder / 'request.json', {'dataset_id': 'a' * 64, 'entry': fx.E, 'target': fx.T, 'horizon': 8,
                                              'demo_contract_version': api.DEMO_CONTRACT_VERSION, 'started': '2026-11-09T00:00:00+00:00'})
    api._write_json(folder / 'result.json', result)
    api._write_json(folder / 'result.sha256.json', {'sha256': api._object_digest(result)})
    api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'hit'})
    return job


def test_graph_overlays_verified_chokes_and_bypass_witnesses(tmp_path, monkeypatch):
    facts = fx.parallel_disjoint()
    result = run(facts)
    job = _store(tmp_path, monkeypatch, result, facts)
    g = api.graph(job)
    assert g['verification']['available'] is True and g['verification']['contract'] == vc.VERIFICATION_CONTRACT
    assert g['overlays']['verified_chokes'] == [] and g['verification']['singleEdgeChokeStatus'] == 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE'
    bypass = g['overlays']['bypass_witness']
    assert bypass, 'every top-3 set leaves the second route open, so each must carry a replayed bypass witness'
    edge_ids = {e['id'] for e in g['edges']}
    for method, ids in bypass.items():
        assert ids and set(ids) <= edge_ids and g['overlayContext']['bypass:' + method]['complete'] is True
    assert all(e['isAction'] is False for e in g['contextEdges'])


def test_exports_separate_verified_chokes_hotspots_and_sets(tmp_path, monkeypatch, shared):
    job = _store(tmp_path, monkeypatch, shared, fx.shared_suffix())
    body = api.export(job, 'json')
    assert body['verification_contract'] == vc.VERIFICATION_CONTRACT and body['verification_status'] == 'VERIFIED'
    text = api.export(job, 'csv').body.decode()
    assert ',verified_choke,' in text and ',policy_hotspot,' in text and ',remediation_set,' in text
    assert 'verification_contract' in text.splitlines()[0].split(',') and 'goal-a-v4-verified-choke-v1' in text.splitlines()[1]
    md = api.export(job, 'md').body.decode()
    assert '## Verified security choke points (goal-a-v4-verified-choke-v1)' in md and vc.HOTSPOT_WARNING in md


def test_historical_result_without_verification_still_opens_and_is_labelled(tmp_path, monkeypatch, shared):
    old = {k: v for k, v in shared.items() if k not in ('choke_verification', 'verification_contract')}
    job = _store(tmp_path, monkeypatch, old, fx.shared_suffix())
    g = api.graph(job)
    assert g['verification']['available'] is False and g['verification']['note'] == 'Verification not available for this historical result'
    assert g['overlays']['verified_chokes'] == [] and g['overlays']['bypass_witness'] == {}
    assert api.export(job, 'json')['verification_status'] == 'Verification not available for this historical result'
    assert 'Verification not available for this historical result' in api.export(job, 'md').body.decode()


def test_h8_cache_entry_without_verification_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    # a current entry in every respect except the verification payload
    stored = {'cache_key': 'k', 'status': 'complete', 'horizon': 8, 'demo_contract_version': api.DEMO_CONTRACT_VERSION,
              'method_set_contract': api.METHOD_SET_CONTRACT, 'q_policy_contract': api.Q_POLICY_CONTRACT}
    api._write_json(tmp_path / 'cache' / 'k' / 'result.json', stored)
    api._write_json(tmp_path / 'cache' / 'k' / 'result.sha256.json', {'sha256': api._object_digest(stored)})
    with pytest.raises(HTTPException) as error:
        api._cached('k')
    assert error.value.detail['reason'] == 'verification_contract_mismatch'


def test_cache_identity_pins_the_verification_contract():
    assert api.demo_contract_identity()['choke_verification_contract'] == vc.VERIFICATION_CONTRACT
    sources = api._source_digest.__code__.co_consts
    assert any('goal_a_v4_verified_choke.py' in str(c) for c in sources)
