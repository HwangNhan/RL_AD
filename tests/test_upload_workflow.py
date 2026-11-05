"""HTTP acceptance through production importer, persistent registry and CLI worker."""
import json
import time
from pathlib import Path

import pytest
from contextlib import contextmanager
from http.client import HTTPConnection
import socket
from threading import Thread
import uvicorn
from snapshot_test_support import payloads, make_zip
from rladpath.api import service as api
from rladpath.graph_cache import PARSER_VERSION


class HttpClient:
    def __init__(self, port): self.port = port
    def request(self, method, path, *, content=None, json=None, headers=None):
        headers = dict(headers or {})
        if json is not None:
            content = __import__('json').dumps(json).encode()
            headers['Content-Type'] = 'application/json'
        connection = HTTPConnection('127.0.0.1', self.port, timeout=60)
        connection.request(method, path, body=content, headers=headers, encode_chunked=True)
        response = connection.getresponse()
        body = response.read().decode()
        connection.close()
        class Result:
            status_code = response.status
            text = body
            def json(self): return __import__('json').loads(self.text)
        return Result()
    def get(self, path): return self.request('GET', path)
    def post(self, path, **kwargs): return self.request('POST', path, **kwargs)


@contextmanager
def live_client():
    sock = socket.socket(); sock.bind(('127.0.0.1', 0))
    server = uvicorn.Server(uvicorn.Config(api.app, log_level='error', interface='asgi3', ws='none'))
    worker = Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic()+5
        while not server.started and time.monotonic()<deadline: time.sleep(.01)
        assert server.started
        yield HttpClient(sock.getsockname()[1])
    finally:
        server.should_exit = True; worker.join(timeout=10); sock.close()


def synthetic_zip(path, *, renamed=True, target_name='target'):
    files = payloads()
    users = [{'ObjectIdentifier': sid, 'Properties': {'name': name, 'enabled': True}, 'Aces': []}
             for sid, name in [('U1', 'entry'), ('U2', 'isolated')]]
    group = {'ObjectIdentifier': 'G1', 'Properties': {'name': target_name}, 'Members': [],
             'Aces': [{'PrincipalSID': 'U1', 'PrincipalType': 'User', 'RightName': 'AddMember', 'IsInherited': False}]}
    for kind, data in [('users', users), ('groups', [group])]:
        files[f'synthetic_{kind}.json'] = json.dumps({'data': data, 'meta': {'type': kind, 'count': len(data), 'version': 6}}).encode()
    if renamed:
        files = {f'object-{i}.json': value for i, value in enumerate(files.values())}
    return make_zip(path, files)


@pytest.fixture
def client(tmp_path_factory, monkeypatch):
    tmp_path = tmp_path_factory.mktemp('u')
    monkeypatch.setattr(api, 'UPLOADS_DIR', tmp_path/'uploads')
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', tmp_path/'registry')
    monkeypatch.setattr(api, 'TASKS_DIR', tmp_path/'tasks')
    monkeypatch.setattr(api, 'JOBS_DIR', tmp_path/'jobs')
    monkeypatch.setattr(api, 'GRAPH_CACHE_DIR', tmp_path/'graph-cache')
    api.clear_dataset_cache()
    with live_client() as client:
        yield client


def upload(client, path):
    return client.post('/api/datasets/upload', content=path.read_bytes(),
                       headers={'Content-Type': 'application/zip', 'X-Upload-Filename': path.name})


def task(client, dataset_id, **overrides):
    return client.post(f'/api/datasets/{dataset_id}/tasks', json={
        'name': 'Unknown lab outcome', 'sourceId': 'U1', 'targetId': 'G1',
        'goalMode': 'MEMBERSHIP_REACHED', 'goalSpec': {'membership_mode': 'direct'},
        'maxSteps': 10, **overrides})


def wait_job(client, run_id):
    deadline = time.monotonic()+30
    while time.monotonic() < deadline:
        record = client.get(f'/api/jobs/{run_id}').json()
        if record['status'] in ('completed', 'failed'):
            return record
        time.sleep(.05)
    pytest.fail('Worker did not terminate')


def test_upload_task_job_roundtrip_and_restart(client, tmp_path):
    path = synthetic_zip(tmp_path/'synthetic.zip')
    response = upload(client, path)
    assert response.status_code == 201, response.text
    dataset = response.json(); identity = dataset['id']
    assert dataset['validationStatus'] == 'validated_pending_review'
    assert dataset['role'] == 'standalone' and dataset['objectCount'] == 3
    assert dataset['sourceZipName'] == path.name and len(dataset['sha256']) == 64
    assert dataset['originalFilename'] == path.name and dataset['fileSize'] == path.stat().st_size
    assert dataset['datasetType'] == 'sharphound_zip' and dataset['parserVersion'] == PARSER_VERSION
    assert dataset['graphSchemaVersion'] == 'capability-multidigraph-v1' and dataset['storageReference'] == 'server_managed_upload'
    assert dataset['collectorVersion'] is None
    assert dataset['quality']['quality_status']=='pending_review'
    assert dataset['quality']['comparison_validity']=='unknown'
    assert len(client.get(f'/api/datasets/{identity}/graph').json()['nodes']) >= 3
    assert client.get('/api/datasets').json()[0]['id'] == identity
    # A new client obtains registration and tasks solely from persisted files.
    with live_client() as restarted:
        assert restarted.get(f'/api/datasets/{identity}').status_code == 200
    created = task(client, identity)
    assert created.status_code == 201, created.text
    spec = created.json()
    assert spec['kind'] == 'analysis_task' and 'expected_reachable' not in spec
    response = client.post('/api/training', json={'datasetId': identity, 'taskId': spec['id'],
                           'algorithm': 'analysis', 'episodes': 3, 'maxSteps': 10})
    assert response.status_code == 202, response.text
    run_id = response.json()['run_id']
    assert wait_job(client, run_id)['status'] == 'completed'
    result = client.get(f'/api/jobs/{run_id}/result').json()
    report = result['artifacts']['analysis_report.json']
    assert report['dataset_id'] == identity and report['task_id'] == spec['id']
    assert report['dijkstra']['reachable'] is True and report['runs'][0]['trained']['success']
    assert report['remediation'][0]['conclusion'] == 'blocked_within_horizon'
    assert client.get(f'/api/jobs/{run_id}/artifacts/q_table_seed_42.json').status_code == 200
    history = client.get(f'/api/analyses?dataset_id={identity}&status=completed').json()
    assert history['total'] == 1 and history['items'][0]['analysis_id'] == run_id
    from unittest.mock import patch
    with patch.object(api.EXECUTOR,'submit',side_effect=AssertionError('reopen must not execute')):
        reopened = client.get(f'/api/analyses/{run_id}/result')
    assert reopened.status_code == 200
    assert reopened.json()['artifacts']['analysis_report.json']['dataset_id'] == identity
    rerun = client.post(f'/api/analyses/{run_id}/rerun')
    assert rerun.status_code == 202 and rerun.json()['run_id'] != run_id
    rerun_id = rerun.json()['run_id']
    assert wait_job(client, rerun_id)['status'] == 'completed'
    assert client.get(f'/api/analyses/{rerun_id}').json()['parent_analysis_id'] == run_id
    rerun_report=client.get(f'/api/analyses/{rerun_id}/result').json()['artifacts']['analysis_report.json']
    assert rerun_report['graph_source']=='validated_graph_cache_hit'
    assert client.get(f'/api/analyses/{run_id}/result').json()['analysis']['analysis_id'] == run_id
    page = client.get(f'/api/analyses?dataset_id={identity}&status=completed&offset=0&limit=1').json()
    assert page['total'] == 2 and len(page['items']) == 1
    duplicate = upload(client, path)
    assert duplicate.status_code == 409 and duplicate.json()['detail']['datasetId'] == identity
    deleted = client.request('DELETE', f'/api/analyses/{run_id}')
    assert deleted.status_code == 200 and deleted.json() == {'status': 'deleted', 'analysis_id': run_id}
    assert client.get(f'/api/analyses/{run_id}').status_code == 404
    assert client.get(f'/api/analyses/{rerun_id}').status_code == 200


def test_invalid_and_bounded_uploads_do_not_register(client, tmp_path, monkeypatch):
    for filename, content in [('bad.zip', b'bad'), ('unsupported.zip', make_zip(tmp_path/'unknown.zip', {'inner.zip': b'bad'}).read_bytes())]:
        response = client.post('/api/datasets/upload', content=content,
                               headers={'Content-Type': 'application/zip', 'X-Upload-Filename': filename})
        assert response.status_code == 422
    monkeypatch.setattr(api, 'MAX_UPLOAD_BYTES', 10)
    assert upload(client, synthetic_zip(tmp_path/'large.zip')).status_code == 413
    assert client.get('/api/datasets').json() == []
    assert not list(api.UPLOADS_DIR.glob('.staging-*'))


def test_task_validation_unreachable_and_budget_exhaustion(client, tmp_path):
    identity = upload(client, synthetic_zip(tmp_path/'synthetic.zip')).json()['id']
    same_endpoint = task(client, identity, sourceId='G1', targetId='G1')
    assert same_endpoint.status_code == 422
    assert 'different' in same_endpoint.json()['detail'].lower()
    for overrides in [{'sourceId': 'missing'}, {'targetId': 'missing'}, {'targetId': 'U2'},
                      {'goalSpec': {'group_sid': 'U2'}}, {'goalMode': 'invalid'},
                      {'goalMode': 'TGS_ACQUIRED', 'targetId': 'U2'}, {'expected_reachable': True}]:
        assert task(client, identity, **overrides).status_code == 422
    spec = task(client, identity, sourceId='U2').json()
    request = {'datasetId': identity, 'taskId': spec['id'], 'algorithm': 'analysis', 'episodes': 2, 'maxSteps': 10}
    run_id = client.post('/api/training', json=request).json()['run_id']
    assert wait_job(client, run_id)['status'] == 'completed'
    report = client.get(f'/api/jobs/{run_id}/result').json()['artifacts']['analysis_report.json']
    assert report['dijkstra']['status'] == 'unreachable' and report['dijkstra']['reachable'] is False
    positive = task(client, identity).json()
    limited = client.post('/api/path-analysis', json={**request, 'taskId': positive['id'], 'algorithm': 'dijkstra', 'maxStates': 1})
    assert limited.json()['status'] == 'inconclusive' and limited.json()['reachable'] is None


def test_failed_build_rolls_back_registry_and_staging(client,tmp_path,monkeypatch):
    from rladpath.api import intake
    import subprocess
    monkeypatch.setattr(intake.subprocess,'run',lambda *a,**kw: subprocess.CompletedProcess([],1,'','simulated graph build failure'))
    response=upload(client,synthetic_zip(tmp_path/'failure.zip'))
    assert response.status_code==422 and 'graph build failure' in response.text
    assert client.get('/api/datasets').json()==[]
    assert list(api.UPLOADS_DIR.iterdir())==[]
    assert not list(api.CONFIG_DATASETS_DIR.glob('*'))


def test_chunked_upload_is_bounded_without_content_length(client,monkeypatch):
    monkeypatch.setattr(api,'MAX_UPLOAD_BYTES',10)
    result=client.post('/api/datasets/upload',content=iter([b'12345678',b'abcdefgh']),
                       headers={'Content-Type':'application/zip','X-Upload-Filename':'chunked.zip'})
    assert result.status_code==413
    assert list(api.UPLOADS_DIR.iterdir())==[]


def test_unknown_schema_and_client_paths_rejected(client,tmp_path):
    files=payloads();files['synthetic_users.json']=b'{"data":[],"meta":{"type":"users","version":999}}'
    assert upload(client,make_zip(tmp_path/'future.zip',files)).status_code==422
    response=client.post('/api/datasets/upload',content=b'zip',headers={
        'Content-Type':'application/zip','X-Upload-Filename':'../escape.zip'})
    assert response.status_code==422
    assert client.get('/api/datasets').json()==[]


def test_same_filename_different_content_does_not_collide(client,tmp_path):
    first_dir=tmp_path/'first';second_dir=tmp_path/'second';first_dir.mkdir();second_dir.mkdir()
    first=upload(client,synthetic_zip(first_dir/'same.zip',target_name='target-one'))
    second=upload(client,synthetic_zip(second_dir/'same.zip',target_name='target-two'))
    assert first.status_code==201 and second.status_code==201
    assert first.json()['id']!=second.json()['id'] and first.json()['sha256']!=second.json()['sha256']


def test_failed_analysis_is_historical_but_never_completed(client,tmp_path,monkeypatch):
    identity=upload(client,synthetic_zip(tmp_path/'failure-job.zip')).json()['id']
    spec=task(client,identity).json()
    import subprocess
    monkeypatch.setattr(api.subprocess,'run',lambda *args,**kwargs: subprocess.CompletedProcess([],1,'','simulated worker failure'))
    response=client.post('/api/training',json={'datasetId':identity,'taskId':spec['id'],'algorithm':'analysis','episodes':2,'maxSteps':10})
    record=wait_job(client,response.json()['run_id'])
    assert record['status']=='failed'
    history=client.get(f'/api/analyses?dataset_id={identity}&status=failed').json()
    assert history['total']==1 and history['items'][0]['result_available'] is False
    assert client.get(f"/api/analyses/{record['run_id']}/result").status_code==409
