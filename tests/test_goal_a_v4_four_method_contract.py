"""Method-set contract goal-a-v4-demo-four-method-v1 for new Demo jobs: exactly Q-learning, Dijkstra, Myopic Greedy v1
and DP; carried in the result, the cache identity and every export; no silent fallback to an earlier contract; historical
jobs stay readable and are never labelled as the current contract. Synthetic data only."""
import json

import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_api
from rladpath.api import grounded_v4_demo_analysis as demo
from goal_a_v4_demo_fixtures import E, T, branch
from test_goal_a_v4_demo_fixed_h8 import _VERIFIED, _start_env, _store, _write_cache, run
from test_goal_a_v4_gpo import S

METHOD_SET = 'goal-a-v4-demo-four-method-v1'
FOUR = ['q', 'dijkstra', 'greedy', 'dp']
HISTORICAL_LABEL = 'Topology Greedy — historical method, not part of the current Demo contract.'


def _key(config_sha):
    return grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                               config_sha256=config_sha, source_sha256='b' * 64)


def test_a_new_result_carries_the_four_method_set_contract():
    result = run(branch())
    assert demo.METHOD_SET_CONTRACT == METHOD_SET
    assert result['method_set_contract'] == METHOD_SET and result['methods'] == FOUR
    assert list(result['metrics']) == FOUR or set(result['metrics']) == set(FOUR)


def test_the_cache_identity_pins_the_method_set_contract(tmp_path, monkeypatch):
    _, config_sha = _start_env(tmp_path, monkeypatch)
    identity = grounded_v4_api.demo_contract_identity()
    assert identity['method_set_contract'] == METHOD_SET and identity['methods'] == FOUR
    # the identity of the same demo contract without a method-set contract (earlier build) gives another key
    from rladpath.api.grounded_v4_jobs import cache_key
    from rladpath.env.goal_a_v4.model import MODEL_VERSION
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, PROFILE_VERSION, TaskIdentity, profile_digest
    earlier = {k: v for k, v in identity.items() if k != 'method_set_contract'}
    profile_sha = profile_digest(TaskIdentity('a' * 64, MODEL_VERSION, PROFILE_VERSION, FULL_PROFILE, S['entry'], S['target'], 8, 20261104))
    old = cache_key(dataset_sha256='a' * 64, model_version=MODEL_VERSION, goal='DOMAIN_ADMIN_PRIVILEGE_V3', entry=S['entry'],
                    target=S['target'], config_sha256=config_sha, source_sha256='b' * 64, horizon_cap=8, seed=1,
                    manifest_seed=20261104, profile_sha256=profile_sha, contract=earlier)
    assert old != _key(config_sha)


@pytest.mark.parametrize('method_set', [None, 'goal-a-v4-demo-five-method-v0'])
def test_a_cache_entry_without_the_four_method_set_contract_never_hits(tmp_path, monkeypatch, method_set):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    stored = {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
              **_VERIFIED, 'metrics': {m: {} for m in FOUR}}
    if method_set:
        stored['method_set_contract'] = method_set
    _write_cache(tmp_path, key, stored)
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert error.value.status_code == 409 and error.value.detail['code'] == 'cache_corrupt' and spawned == []


def test_a_current_four_method_cache_entry_hits_without_a_worker(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    _write_cache(tmp_path, key, {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                 'method_set_contract': METHOD_SET, 'q_policy_contract': demo.Q_POLICY_CONTRACT, **_VERIFIED, 'metrics': {m: {} for m in FOUR}})
    res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert res['cache'] == 'hit' and spawned == []


def test_every_export_of_a_new_job_records_the_method_set_contract_and_only_four_methods(tmp_path, monkeypatch):
    result = run(branch())
    job = 'e' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'method_set_contract': METHOD_SET})
    body = grounded_v4_api.export(job, 'json')
    assert body['method_set_contract'] == METHOD_SET and body['methods'] == FOUR
    import csv as csv_module
    import io
    csv = grounded_v4_api.export(job, 'csv').body.decode()
    rows = list(csv_module.reader(io.StringIO(csv)))   # RFC 4180 parsing: T2 text fields contain quoted commas
    header = rows[0]
    assert 'method_set_contract' in header
    assert {row[header.index('method')] for row in rows[1:] if row[header.index('record')] == 'metric'} == set(FOUR)
    md = grounded_v4_api.export(job, 'md').body.decode()
    assert f'| method_set_contract | `{METHOD_SET}` |' in md
    status = grounded_v4_api.status(job)
    assert status['task']['methodSetContract'] == METHOD_SET


def test_historical_label_text_and_no_upgrade_of_a_five_method_job(tmp_path, monkeypatch):
    current = run(branch())
    old = {k: v for k, v in current.items() if k not in ('methods', 'method_set_contract')}
    old.update(demo_contract_version='goal-a-v4-demo-fixed-h8-myopic-v1', topology_greedy_version='topology-greedy-lookahead-v1',
               metrics={**current['metrics'], 'topology_greedy': current['metrics']['dijkstra']},
               remediation={**current['remediation'], 'topology_greedy': current['remediation']['dijkstra']})
    job = 'f' * 32
    _store(tmp_path, monkeypatch, job, old, {'demo_contract_version': 'goal-a-v4-demo-fixed-h8-myopic-v1'})
    body = grounded_v4_api.export(job, 'json')
    assert body['method_labels']['topology_greedy'] == HISTORICAL_LABEL
    assert body['method_set_contract'] is None                        # never labelled with the current method set
    assert 'method_set_contract' not in grounded_v4_api.status(job)['result']
    assert grounded_v4_api.status(job)['task'].get('methodSetContract') is None


def test_an_earlier_four_method_job_without_a_method_set_contract_is_not_labelled_current(tmp_path, monkeypatch):
    current = run(branch())
    interim = {k: v for k, v in current.items() if k != 'method_set_contract'}
    job = '1' * 32
    _store(tmp_path, monkeypatch, job, interim, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION})
    body = grounded_v4_api.export(job, 'json')
    assert body['method_set_contract'] is None and grounded_v4_api.status(job)['status'] == 'completed'


def test_the_method_list_has_one_source_for_api_survey_and_exports(tmp_path, monkeypatch):
    assert list(demo.METHOD_KEYS) == FOUR
    result = run(branch())
    job = '2' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'method_set_contract': METHOD_SET})
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)
    contract = grounded_v4_api.task_survey('a' * 64)['contract']
    assert contract['methods'] == list(demo.METHOD_KEYS) and contract['methodSetContract'] == METHOD_SET
    assert [m for m, _ in grounded_v4_api._method_labels(result)] == list(demo.METHOD_KEYS)
    assert json.loads(json.dumps(grounded_v4_api.export(job, 'json')))['methods'] == list(demo.METHOD_KEYS)


def test_automatic_then_manual_on_the_same_task_share_the_scientific_cache_and_keep_their_own_provenance(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    first = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                   selectionMode='auto', selectionProfile='ACL_PROFILE'))
    assert first['cache'] == 'miss' and spawned == [first['analysisId']]
    # the worker publishes the result under the scientific key (selection mode is not part of it)
    result = {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
              'method_set_contract': METHOD_SET, 'q_policy_contract': demo.Q_POLICY_CONTRACT, **_VERIFIED, 'metrics': {m: {'return': 1.0} for m in FOUR}, 'witness': [], 'actions': {}}
    _write_cache(tmp_path, key, result)
    for name in ('result.json', 'result.sha256.json'):
        (tmp_path / 'jobs' / first['analysisId'] / name).write_text((tmp_path / 'cache' / key / name).read_text())
    grounded_v4_api._WORKERS.clear()
    second = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                    selectionMode='manual', selectionProfile='ACL_PROFILE'))
    assert second['cache'] == 'hit' and spawned == [first['analysisId']] and second['result']['metrics'] == result['metrics']
    a, m = grounded_v4_api.status(first['analysisId']), grounded_v4_api.status(second['analysisId'])
    assert (a['task']['selectionMode'], m['task']['selectionMode']) == ('auto', 'manual')
    assert a['task']['entry'] == m['task']['entry'] == S['entry'] and m['task']['selectionProfile'] == 'ACL_PROFILE'
    assert a['task']['profile'] == m['task']['profile'] == 'FULL_PROFILE'
    assert a['task']['methodSetContract'] == m['task']['methodSetContract'] == METHOD_SET


@pytest.mark.parametrize('mode', ['auto', 'manual'])
def test_a_start_response_carries_the_task_header_of_the_current_request_also_on_a_cache_hit(tmp_path, monkeypatch, mode):
    """UAT 2026-11-10: a cache-hit start returned no task, so the page showed no header / Selection for that job."""
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    _write_cache(tmp_path, key, {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                 'method_set_contract': METHOD_SET, 'q_policy_contract': demo.Q_POLICY_CONTRACT, **_VERIFIED, 'metrics': {m: {} for m in FOUR}})
    res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                 selectionMode=mode, selectionProfile='ACL_PROFILE'))
    assert res['cache'] == 'hit' and spawned == []
    task = res['task']
    assert (task['entry'], task['target'], task['selectionMode'], task['selectionProfile'], task['profile'], task['methodSetContract']) == (
        S['entry'], S['target'], mode, 'ACL_PROFILE', 'FULL_PROFILE', METHOD_SET)
    assert grounded_v4_api.status(res['analysisId'])['task'] == task


def test_a_start_response_carries_the_task_header_on_a_cache_miss(tmp_path, monkeypatch):
    spawned, _ = _start_env(tmp_path, monkeypatch)
    res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                 selectionMode='auto', selectionProfile='ACL_PROFILE'))
    assert res['cache'] == 'miss' and spawned == [res['analysisId']]
    assert res['task']['selectionMode'] == 'auto' and res['task']['entry'] == S['entry'] and res['task']['profile'] == 'FULL_PROFILE'
