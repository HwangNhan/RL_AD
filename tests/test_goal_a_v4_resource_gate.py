"""Resource feasibility gate (contract goal-a-v4-resource-gate-v1): the same FULL_PROFILE universe the worker builds, under a
versioned operational budget, run before any job folder or worker exists. Synthetic data only."""
import ast
import json
import threading
from pathlib import Path

import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_api as api
from rladpath.api import grounded_v4_resource_gate as rg
from goal_a_v4_demo_fixtures import D, E, T, _facts, chain

SMALL = {**rg.BUDGET, 'maxUniverseStates': 40}


def fan(n):
    """Entry controls n users; each can add itself to the target group: witness length 2, universe ~2^n states."""
    users = [f'{D}-{1200 + i}' for i in range(n)]
    types = {E: 'User', T: 'Group', **{u: 'User' for u in users}}
    rights = [(E, 'GenericAll', u) for u in users] + [(u, 'GenericAll', T) for u in users]
    return _facts(types, rights)


def test_budget_is_versioned_central_and_far_below_the_hard_cap():
    from rladpath.env.goal_a_v3.model import MAX_UNIVERSE_STATES
    b = rg.BUDGET
    assert b['budgetVersion'] and rg.RESOURCE_GATE_CONTRACT == 'goal-a-v4-resource-gate-v1'
    assert 0 < b['maxUniverseStates'] < MAX_UNIVERSE_STATES and b['hardCapStates'] == MAX_UNIVERSE_STATES
    for k in ('maxUniverseActions', 'timeLimitSeconds', 'memoryLimitBytes', 'meaning'):
        assert b[k]
    assert 'operational' in b['meaning'] and 'not a scientific' in b['meaning']


def test_a_small_task_passes_with_exact_counts():
    g = rg.check_task(chain(3), E, T)
    assert g['status'] == rg.OK and g['trainable'] is True and g['exact'] is True
    assert g['stage'] == 'full_profile_universe' and 0 < g['observedStates'] <= rg.BUDGET['maxUniverseStates']


def test_a_small_witness_with_a_large_full_universe_is_rejected_at_the_universe_stage():
    facts = fan(8)
    assert api._trainable_preflight(facts, E, T) is None          # the old preflight alone accepts it
    g = rg.check_task(facts, E, T, budget=SMALL)
    assert g['status'] == rg.EXCEEDED and g['trainable'] is False and g['stage'] == 'full_profile_universe'
    assert g['observedStatesLowerBound'] > SMALL['maxUniverseStates'] and g['exact'] is False
    assert g['stateLimit'] == 40 and g['dStar'] == 2


def test_timeout_cancellation_and_memory_budget_stop_the_gate_early():
    t = iter(range(0, 10**6, 100))
    g = rg.check_task(fan(8), E, T, budget={**rg.BUDGET, 'timeLimitSeconds': 1}, clock=lambda: next(t))
    assert g['status'] == rg.EXCEEDED and g['stage'] == 'time_limit' and g['trainable'] is False
    cancel = threading.Event()
    cancel.set()
    g = rg.check_task(fan(8), E, T, cancel=cancel)
    assert g['status'] == rg.UNKNOWN and g['stage'] == 'cancelled' and g['trainable'] is False
    rss = iter(range(0, 10**12, 10**9))
    g = rg.check_task(fan(8), E, T, budget={**rg.BUDGET, 'memoryLimitBytes': 10**9}, rss=lambda: next(rss))
    assert g['status'] == rg.EXCEEDED and g['stage'] == 'memory_limit'


def test_no_path_and_goal_at_start_are_not_trainable():
    no_path = _facts({E: 'User', T: 'Group'}, [])
    g = rg.check_task(no_path, E, T)
    assert g['status'] == rg.NOT_TRAINABLE and g['trainable'] is False


def test_structured_error_carries_limits_and_no_traceback():
    g = rg.check_task(fan(8), E, T, budget=SMALL)
    err = rg.structured_error(g)
    assert err['code'] == 'RESOURCE_LIMIT_EXCEEDED' and err['trainable'] is False
    for k in ('stage', 'observedStatesLowerBound', 'observedActions', 'stateLimit', 'actionLimit', 'timeLimitSeconds',
              'memoryLimitBytes', 'resourceGateContract'):
        assert k in err
    text = json.dumps(err)
    assert 'Traceback' not in text and '\\\\' not in text and 'File "' not in text


def test_cache_key_changes_with_every_identity_field():
    base = dict(dataset_sha256='a' * 64, entry=E, target=T, task_identity='t', horizon=8, profile='FULL_PROFILE',
                model_digest='m', selector_contract='s', gate_contract=rg.RESOURCE_GATE_CONTRACT, budget_version='b')
    k = rg.gate_cache_key(**base)
    for field, value in (('horizon', 7), ('model_digest', 'm2'), ('profile', 'ACL_PROFILE'), ('entry', 'x'),
                         ('selector_contract', 's2'), ('gate_contract', 'g2'), ('budget_version', 'b2'), ('dataset_sha256', 'b' * 64)):
        assert rg.gate_cache_key(**{**base, field: value}) != k, field


def test_gate_source_reads_no_q_reward_dp_or_outcome():
    tree = ast.parse(Path(rg.__file__).read_text(encoding='utf8'))
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {'solve', 'evaluate', 'train', 'outcome_distribution', 'outcome', 'q_table', 'reward'}


# ------------------------------------------------------------------ API: refused before any job, worker or history
def _api_env(tmp_path, monkeypatch, facts):
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(api, '_facts', lambda loaded: (facts, []))
    monkeypatch.setattr(api, 'facts_from_sharphound', lambda loaded: facts)
    monkeypatch.setattr(api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(api, '_WORKERS', {})
    spawned = []
    monkeypatch.setattr(api, '_spawn_worker', lambda directory: spawned.append(directory.name))
    return spawned


@pytest.mark.parametrize('mode', ['auto', 'manual'])
def test_start_job_refuses_an_oversized_task_with_0_workers_0_jobs_0_history(tmp_path, monkeypatch, mode):
    spawned = _api_env(tmp_path, monkeypatch, fan(8))
    monkeypatch.setattr(rg, 'BUDGET', SMALL)
    with pytest.raises(HTTPException) as error:
        api.start_job(api.StartRequest(datasetId='a' * 64, entry=E, target=T, selectionMode=mode))
    detail = error.value.detail
    assert error.value.status_code == 409 and detail['code'] == 'RESOURCE_LIMIT_EXCEEDED' and detail['trainable'] is False
    assert detail['stage'] == 'full_profile_universe' and detail['resourceGateContract'] == rg.RESOURCE_GATE_CONTRACT
    assert spawned == [] and not (tmp_path / 'jobs').exists() and api.history()['analyses'] == []


def test_start_job_accepts_a_task_inside_the_budget_and_records_the_gate(tmp_path, monkeypatch):
    spawned = _api_env(tmp_path, monkeypatch, chain(3))
    res = api.start_job(api.StartRequest(datasetId='a' * 64, entry=E, target=T))
    assert res['cache'] == 'miss' and spawned == [res['analysisId']]
    req = json.loads((tmp_path / 'jobs' / res['analysisId'] / 'request.json').read_text())
    assert req['resource_gate']['status'] == rg.OK and req['resource_gate']['resourceGateContract'] == rg.RESOURCE_GATE_CONTRACT


def test_a_stale_or_tampered_gate_cache_entry_is_never_trusted(tmp_path, monkeypatch):
    spawned = _api_env(tmp_path, monkeypatch, fan(8))
    monkeypatch.setattr(rg, 'BUDGET', SMALL)
    key = api.resource_gate_key('a' * 64, E, T)
    api._write_json(tmp_path / 'resource_gates' / f'{key}.json',
                    {'status': rg.OK, 'trainable': True, 'resourceGateContract': 'goal-a-v4-resource-gate-v0', 'key': key})
    with pytest.raises(HTTPException) as error:
        api.start_job(api.StartRequest(datasetId='a' * 64, entry=E, target=T))
    assert error.value.detail['code'] == 'RESOURCE_LIMIT_EXCEEDED' and spawned == []
