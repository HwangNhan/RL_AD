"""POST /api/v2/analyze: train in place on an uploaded SharpHound ZIP, compare with BFS/Dijkstra/DP, rank choke points."""
import json
import time
from pathlib import Path

import pytest

from rladpath.api import service as api
from rladpath.experiment_v2 import online
from rladpath.experiment_v2.lock import LockError
from test_experiment_v2 import make_env, params
from test_upload_workflow import live_client, synthetic_zip, upload

FAST = {'qEpisodes': 200, 'qSeeds': 1, 'simEpisodes': 200, 'rolloutEpisodes': 200, 'verifyGroundTruth': True}


@pytest.fixture
def client(tmp_path_factory, monkeypatch):
    tmp_path = tmp_path_factory.mktemp('v2')
    monkeypatch.setattr(api, 'UPLOADS_DIR', tmp_path/'uploads')
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', tmp_path/'registry')
    monkeypatch.setattr(api, 'TASKS_DIR', tmp_path/'tasks')
    monkeypatch.setattr(api, 'JOBS_DIR', tmp_path/'jobs')
    monkeypatch.setattr(api, 'V2_JOBS_DIR', tmp_path/'v2jobs')
    monkeypatch.setattr(api, 'GRAPH_CACHE_DIR', tmp_path/'graph-cache')
    monkeypatch.setattr(api, 'V2_PROCS', {})
    api.clear_dataset_cache()
    with live_client() as client:
        yield client


@pytest.fixture
def dataset(client, tmp_path):
    response = upload(client, synthetic_zip(tmp_path/'synthetic.zip'))
    assert response.status_code == 201, response.text
    return response.json()['id']


def wait(client, job_id, limit=90):
    deadline = time.monotonic()+limit
    while time.monotonic() < deadline:
        record = client.get(f'/api/v2/analyze/{job_id}').json()
        if record['status'] in ('completed', 'failed'):
            return record
        time.sleep(.1)
    pytest.fail('analysis did not finish')


def start(client, dataset, **overrides):
    body = {'datasetId': dataset, 'entry': 'U1', 'target': 'G1', 'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 6,
            **FAST, **overrides}
    return client.post('/api/v2/analyze', json=body)


def test_end_to_end_on_an_uploaded_zip(client, dataset):
    started = start(client, dataset)
    assert started.status_code == 202, started.text
    record = wait(client, started.json()['jobId'])
    assert record['status'] == 'completed', record
    result = record['result']
    assert set(result['methods']) == {'bfs', 'dijkstra', 'dijkstra_replan', 'exact_dp', 'q_learning'}
    q = result['methods']['q_learning']
    assert [step['type'] for step in q['route']] == ['ADD_MEMBER'] and q['route'][0]['capability'] == 'AddMember'
    assert q['routeAgreement'] == {'seedsWithThisRoute': 1, 'seeds': 1} and q['training'][0]['seed'] == 5001
    assert result['training']['episodesPerSeed'] == 200 and result['training']['simulationEpisodes'] == 200
    assert result['chokePoints'] == [] and 'phạm vi thứ cấp' in result['chokePointNote']
    terminal = result['terminalTransitions'][0]  # one-hop task: the only dependency is the last step into the target
    assert terminal['capability'] == 'AddMember' and terminal['sourceName'] == 'entry'
    assert result['groundTruth']['status'] == 'complete'
    assert terminal['groundTruth']['scope'] == 'terminal_transition'
    assert {row['method'] for row in result['comparison']} == set(result['methods'])
    from rladpath.experiment_v2.context import read_config
    assert result['configSha256'] == read_config()['config_sha256']
    assert 'giả định' in result['scopeNotice'] and 'khuyến nghị' in result['scopeNotice']
    assert 'remediation' not in json.dumps(result).lower().replace('"scopenotice"', '')


def test_wait_seconds_returns_the_finished_record_in_one_call(client, dataset):
    response = start(client, dataset, waitSeconds=60)
    assert response.status_code == 202 and response.json()['status'] == 'completed'
    assert response.json()['result']['task']['entryName'] == 'entry'


def test_goal_that_cannot_be_reached_is_reported_not_hidden(client, dataset):
    record = wait(client, start(client, dataset, entry='U2').json()['jobId'])
    assert record['status'] == 'failed' and record['error']['code'] == 'goal_unreachable'
    assert 'horizon' in record['error']['message']


def test_invalid_requests_are_rejected_before_any_worker_starts(client, dataset):
    assert start(client, dataset, target='U1').status_code == 422
    assert start(client, dataset, entry='missing').status_code == 422
    assert start(client, dataset, horizon=0).status_code == 422
    assert start(client, dataset, goalMode='NOT_A_GOAL').status_code == 422
    assert start(client, dataset, qSeeds=9).status_code == 422
    assert start(client, 'UP_UNKNOWN').status_code == 404
    assert client.get('/api/v2/analyze/not-a-job').status_code == 404
    assert client.get('/api/v2/analyze/' + 'a'*32).status_code == 404
    assert not any(api.V2_JOBS_DIR.glob('*')) if api.V2_JOBS_DIR.exists() else True


def test_only_one_analysis_runs_at_a_time(client, dataset):
    class Busy:
        def poll(self): return None
    api.V2_PROCS['busy'] = (Busy(), time.perf_counter())
    response = start(client, dataset)
    assert response.status_code == 429


def test_a_job_over_its_time_limit_is_killed_and_reported(client, dataset):
    job_id = 'b'*32
    directory = api.V2_JOBS_DIR/job_id
    directory.mkdir(parents=True)
    (directory/'request.json').write_text(json.dumps({'datasetId': dataset, 'entry': 'U1', 'target': 'G1',
                                                      'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 6, 'timeoutSeconds': 10}))

    class Stuck:
        killed = False
        def poll(self): return None if not self.killed else -9
        def kill(self): self.killed = True
        def wait(self, timeout=None): return -9
    stuck = Stuck()
    api.V2_PROCS[job_id] = (stuck, time.perf_counter()-100)
    record = client.get(f'/api/v2/analyze/{job_id}').json()
    assert stuck.killed and record['status'] == 'failed' and record['error']['code'] == 'timeout'


def small_chain():
    edges = [('E', 'A'), ('A', 'T')]
    env, _ = make_env(edges, {e: params() for e in edges})
    return env.G, env.actions_dict


def request(**overrides):
    return {'entry': 'E', 'target': 'T', 'goalMode': 'OBJECT_CONTROL', 'horizon': 5, **FAST, **overrides}


def test_analyze_reports_missing_action_types_by_name(monkeypatch):
    graph, actions = small_chain()
    cfg, table = online.merged_table()
    monkeypatch.setattr(online, 'merged_table', lambda: (cfg, {**table, 'rows': {k: v for k, v in table['rows'].items()
                                                                                   if k[0] != 'ADMIN_ACCESS'}}))
    with pytest.raises(online.AnalysisError) as error:
        online.analyze(request(), graph, actions)
    assert error.value.code == 'missing_action_types' and 'ADMIN_ACCESS/AdminTo' in error.value.message


def test_analyze_refuses_graphs_that_are_too_large_to_train_in_place(monkeypatch):
    graph, actions = small_chain()
    monkeypatch.setattr(online, 'MAX_SLICE_ACTIONS', 1)
    with pytest.raises(online.AnalysisError) as error:
        online.analyze(request(), graph, actions)
    assert error.value.code == 'graph_too_large' and error.value.http == 413


def test_analyze_stops_with_a_timeout_error_instead_of_hanging():
    graph, actions = small_chain()
    with pytest.raises(online.AnalysisError) as error:
        online.analyze(request(timeoutSeconds=-1), graph, actions)
    assert error.value.code == 'timeout'


def test_worker_reports_a_broken_lock_as_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(online, 'verify_lock', lambda cfg, root: (_ for _ in ()).throw(LockError('locked files changed')))
    graph, actions = small_chain()
    monkeypatch.setattr(online, 'load_graph', lambda path, root: ({}, graph, actions))
    (tmp_path/'request.json').write_text(json.dumps({**request(), 'configPath': 'x', 'root': 'y'}))
    assert online.main([str(tmp_path/'request.json'), str(tmp_path/'out')]) == 3
    error = json.loads((tmp_path/'out'/'error.json').read_text())
    assert error['code'] == 'config_not_locked' and 'locked files changed' in error['message']


def test_exact_dp_deadline_is_reported_as_too_large_not_as_a_wrong_answer():
    from rladpath.experiment_v2 import policies as pol
    env, _ = make_env([('E', 'A'), ('A', 'T')], {('E', 'A'): params(), ('A', 'T'): params()})
    with pytest.raises(pol.TooLarge):
        pol.exact_dp(env, deadline=time.perf_counter()-1)


def test_two_hop_task_ranks_the_internal_dependency_first_with_exact_ground_truth():
    graph, actions = small_chain()
    result = online.analyze(request(), graph, actions)
    top = result['chokePoints'][0]
    assert top['rank'] == 1 and top['capability'] == 'AdminTo' and top['sourceName'] == 'E' and top['targetName'] == 'A'
    assert top['groundTruth']['label'] == 'hard_internal_choke_point' and result['groundTruth']['status'] == 'complete'
    assert result['chokePointNote'] is None
    assert [s['type'] for s in result['methods']['bfs']['route']] == ['ADMIN_ACCESS', 'ADMIN_ACCESS']
    assert result['methods']['q_learning']['route'] == result['methods']['dijkstra']['route']
    assert result['totalSeconds'] < 60


def test_ground_truth_is_opt_in_and_skipped_when_little_time_is_left():
    graph, actions = small_chain()
    off = online.analyze(request(verifyGroundTruth=False), graph, actions)
    assert off['groundTruth']['status'] == 'not_requested' and 'ground_truth' not in off['timingsSeconds']
    assert off['chokePoints'][0]['groundTruth'] is None
    short = online.analyze(request(timeoutSeconds=30), graph, actions)
    assert short['groundTruth']['status'] == 'skipped_no_time' and any('không đủ thời gian' in n for n in short['notes'])


def test_request_defaults_keep_the_demo_fast():
    assert api.V2AnalyzeRequest(datasetId='d', entry='a', target='b').verifyGroundTruth is False
