import time
from threading import BoundedSemaphore
from pathlib import Path
import subprocess
import pytest
from fastapi import HTTPException
from rladpath.api import service as api


def _has_kap():
    try:
        return any(p.is_file() and 'A1_KAP_DEMO_01' in p.read_text(encoding='utf-8') for p in api.CONFIG_DATASETS_DIR.glob('*.yaml'))
    except Exception:
        return False

skip_if_no_kap = pytest.mark.skipif(not _has_kap(), reason="A1_KAP_DEMO_01 historical dataset not in active workspace")


@skip_if_no_kap
def test_api_counts_and_candidates_are_from_actual_kap():
    summary=api.get_dataset_summary('A1_KAP_DEMO_01')
    assert (summary['nodeCount'],summary['edgeCount'],summary['actionCount'])==(316,919,642)
    assert api.get_dataset_sources('A1_KAP_DEMO_01')[0]['id']=='AUTHENTICATED_ATTACKER_SID'
    assert api.get_dataset_targets('A1_KAP_DEMO_01')[0]['id'].endswith('-1104')
    with pytest.raises(HTTPException) as caught:api.get_dataset_sources('missing')
    assert caught.value.status_code==404


@skip_if_no_kap
def test_api_refuses_mismatched_scenario_or_endpoints():
    with pytest.raises(HTTPException):api.selected(api.TrainingRequest(datasetId='A1_KAP_DEMO_01',scenarioId='LOCAL-ADMIN-01'))
    with pytest.raises(HTTPException):api.selected(api.TrainingRequest(datasetId='A1_KAP_DEMO_01',sourceId='fake'))
    with pytest.raises(HTTPException):api.get_job('../source')


@skip_if_no_kap
def test_actual_job_honors_dataset_scenario_seed_and_hyperparameters(tmp_path,monkeypatch):
    monkeypatch.setattr(api,'JOBS_DIR',tmp_path/'jobs')
    request=api.TrainingRequest(datasetId='A1_KAP_DEMO_01',scenarioId='KAP-COMBINED-WIN02',seed=43,episodes=5)
    record=api.start_training(request);run_id=record['run_id']
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        record=api.get_job(run_id)
        if record['status'] in ('completed','failed'):break
        time.sleep(.05)
    assert record['status']=='completed',record
    result=api.get_job_result(run_id)['artifacts']['run_metadata.json']
    assert result['dataset_id']=='A1_KAP_DEMO_01' and result['scenario_id']=='KAP-COMBINED-WIN02'
    assert result['seed']==43 and result['episodes']==5
    assert Path(api.JOBS_DIR/run_id/'job.json').exists()


def test_job_failure_is_persisted_and_capacity_released(tmp_path,monkeypatch):
    monkeypatch.setattr(api,'SLOTS',BoundedSemaphore(1))
    assert api.SLOTS.acquire(False)
    def fail(*args,**kwargs):raise subprocess.TimeoutExpired('owned child',120)
    monkeypatch.setattr(api.subprocess,'run',fail)
    record={'run_id':'a'*32,'status':'queued'}
    api.execute_job(tmp_path,record,['unused'])
    assert record['status']=='failed' and record['error']['type']=='TimeoutExpired'
    assert (tmp_path/'job.json').exists() and api.SLOTS.acquire(False)


@skip_if_no_kap
def test_limited_path_analysis_reports_inconclusive():
    result=api.path_analysis(api.PathRequest(datasetId='A1_KAP_DEMO_01',scenarioId='KAP-COMBINED-WIN02',maxStates=1))
    assert result['status']=='inconclusive' and result['reachable'] is None


@skip_if_no_kap
def test_risk_jobs_require_matching_scoped_parameters_and_gamma_one(tmp_path,monkeypatch):
    from synthetic_inputs import install_api_inputs
    with monkeypatch.context() as scoped:
        install_api_inputs(tmp_path/'generated',scoped,api)
        with pytest.raises(HTTPException,match='gamma=1'):
            api.start_training(api.TrainingRequest(datasetId='SYNTHETIC_STEALTH',scenarioId='SYNTHETIC-STEALTH-CHOICE',algorithm='analysis',rewardProfile='RISK_UTILITY_V1'))
        assert api.get_risk_readiness('SYNTHETIC_STEALTH')['profiles'][0]['ready'] is True
        with pytest.raises(HTTPException):
            api.path_analysis(api.PathRequest(datasetId='SYNTHETIC_STEALTH',rewardProfile='RISK_UTILITY_V1',gamma=1))
    with pytest.raises(HTTPException):
        api.start_training(api.TrainingRequest(datasetId='A1_KAP_DEMO_01',scenarioId='KAP-COMBINED-WIN02',algorithm='analysis',gamma=1,rewardProfile='RISK_UTILITY_V1',riskProfileId='synthetic-stealth-v1'))
    assert not api.get_risk_readiness('A1_KAP_DEMO_01')['profiles']



def test_actual_risk_job_saves_parameter_fingerprint_and_report(tmp_path,monkeypatch):
    from synthetic_inputs import install_api_inputs
    install_api_inputs(tmp_path/'generated',monkeypatch,api)
    monkeypatch.setattr(api,'JOBS_DIR',tmp_path/'jobs')
    request=api.TrainingRequest(datasetId='SYNTHETIC_STEALTH',scenarioId='SYNTHETIC-STEALTH-CHOICE',algorithm='analysis',
                                gamma=1,rewardProfile='RISK_UTILITY_V1',riskProfileId='synthetic-stealth-v1',episodes=20,maxSteps=3)
    job=api.start_training(request);deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        job=api.get_job(job['run_id'])
        if job['status'] in ('completed','failed'):break
        time.sleep(.05)
    assert job['status']=='completed',job
    result=api.get_job_result(job['run_id'])['artifacts']
    assert result['analysis_report.json']['risk_model']['sha256']==result['run_metadata.json']['risk_profile_sha256']
    assert result['analysis_report.json']['hyperparameters']['gamma']==1
    download=api.download_artifact(job['run_id'],'benchmark.csv')
    assert Path(download.path).read_text().startswith('seed,method,')
    with pytest.raises(HTTPException):api.download_artifact(job['run_id'],'../job.json')


def test_get_latest_benchmark_returns_choke_and_amortized():
    api._LATEST_BENCHMARK_CACHE = {'key': None, 'data': None}
    res = api.get_latest_benchmark()
    assert res is not None
    assert 'choke_point' in res and res['choke_point'] is not None
    assert res['choke_point']['analysis']['methods']['rl_derived']['reachability_reduction'] == 1.0
    assert res['choke_point']['analysis']['methods']['rl_derived']['confirmed_blocked_pairs'] == 1
    assert res['choke_point']['analysis']['methods']['rl_derived']['alternative_paths_found'] is False
    assert 'amortized' in res and res['amortized'] is not None
    amortized = res['amortized']['report']
    assert amortized['comparison_valid'] is False
    assert amortized['comparison_status'] == 'unavailable_incomparable_outcomes'
    assert amortized['validation']['q_learning']['replay_passed'] is True
    assert amortized['validation']['bfs']['status'] == 'inconclusive'
    assert amortized['break_even']['n_star_cold_bfs'] is None
    assert amortized['break_even']['n_star_warm_bfs'] is None
    assert all(row['speedup_ratio'] is None for row in amortized['amortized_table_cold_bfs'])
    for method_name in ('bfs_single_path', 'dijkstra_single_path'):
        method = res['choke_point']['analysis']['methods'][method_name]
        assert method['planner_status'] == 'inconclusive'
        assert method['method_status'] == 'inconclusive_no_ranked_path'
        assert method['ranked_candidates_available'] == 0
        assert method['candidates_selected'] == 0
        assert method['candidate_fill_count'] == 0

    # Test cache returns same data
    cached = api.get_latest_benchmark()
    assert cached is res


def test_get_latest_benchmark_404_when_missing(tmp_path, monkeypatch):
    api._LATEST_BENCHMARK_CACHE = {'key': None, 'data': None}
    empty_dir = tmp_path / 'empty_root'
    empty_dir.mkdir()
    monkeypatch.setattr(api, 'ROOT', empty_dir)
    with pytest.raises(HTTPException) as caught:
        api.get_latest_benchmark()
    assert caught.value.status_code == 404

