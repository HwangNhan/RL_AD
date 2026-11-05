"""grounded_release_hardening_v1: the whole release flow over HTTP, with the TRAINER MOCKED.

upload -> endpoints -> analysis (cache miss) -> analysis (cache hit) -> history -> export -> final evidence. The worker runs in
this process so the trainer can be replaced: no Q-learning episode runs here. The numbers of the mocked Q table mean nothing;
what is under test is the flow around it.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.api import service as api
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
from rladpath.training import grounded_q_trainer_v2 as gq
from test_upload_workflow import live_client, synthetic_zip


class FinishedWorker:
    """Stands for a worker that has already finished."""
    pid = None

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        raise AssertionError('a finished worker is never killed')


@pytest.fixture
def flow(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'UPLOADS_DIR', tmp_path / 'uploads')
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', tmp_path / 'registry')
    monkeypatch.setattr(api, 'GRAPH_CACHE_DIR', tmp_path / 'graph-cache')
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path / 'analyses')
    monkeypatch.setattr(gapi, 'CACHE_DIR', tmp_path / 'qcache')
    monkeypatch.setattr(gapi, 'PROCS', {})
    api.clear_dataset_cache()
    trainings = []

    def mock_train(env, seed, hp, episodes, filtered=True, expected_manifest_sha256=None):
        trainings.append({'seed': seed, 'episodes': episodes, 'filtered': filtered, 'manifest': expected_manifest_sha256})
        return {}, {'sampled_outcomes': 0}

    real_popen = gapi.subprocess.Popen

    def inline_worker(command, **kwargs):
        if command[1:3] != ['-m', 'rladpath.experiment_v2.grounded_analysis_v1']:   # the ZIP intake's own subprocess stays real
            return real_popen(command, **kwargs)
        ga.main(command[3:])
        return FinishedWorker()
    monkeypatch.setattr(gq, 'train', mock_train)
    monkeypatch.setattr(gapi.subprocess, 'Popen', inline_worker)
    with live_client() as client:
        yield client, trainings, tmp_path


def post_zip(client, path, route='/api/analysis/grounded-v2/upload'):
    return client.post(route, content=Path(path).read_bytes(), headers={'content-type': 'application/zip', 'x-upload-filename': Path(path).name})


def test_upload_analysis_cache_history_export_and_evidence(flow):
    client, trainings, tmp = flow
    uploaded = post_zip(client, synthetic_zip(tmp / 'synthetic.zip'))
    assert uploaded.status_code == 201, uploaded.text
    dataset_id = uploaded.json()['id']

    endpoints = client.get(f'/api/analysis/grounded-v2/datasets/{dataset_id}/endpoints').json()
    names = {n['name'].split('@')[0].lower(): n['id'] for n in endpoints['nodes']}
    body = {'datasetId': dataset_id, 'entry': names['entry'], 'target': names['target'], 'goalMode': 'MEMBERSHIP_REACHED'}

    first = client.post('/api/analysis/grounded-v2', json=body)
    assert first.status_code == 202, first.text
    assert first.json()['status'] == 'completed', first.text
    q_first = first.json()['result']['methods']['q_learning']
    assert q_first['cache']['status'] == 'miss' and q_first['episodes'] == 50000

    second = client.post('/api/analysis/grounded-v2', json=body)
    assert second.status_code == 202 and second.json()['status'] == 'completed', second.text
    assert second.json()['result']['methods']['q_learning']['cache']['status'] == 'hit'

    assert len(trainings) == 1, 'the cache hit must not train'
    assert trainings[0]['episodes'] == 50000 and trainings[0]['filtered'] is True

    result = first.json()['result']
    assert list(result['methods']) == ['q_learning', 'dijkstra', 'greedy']
    assert result['metadata']['thesisEvidence'] is False and result['metadata']['holdoutIncluded'] is False

    rows = client.get('/api/analysis/grounded-v2/history').json()['analyses']
    assert len(rows) == 2 and {r['status'] for r in rows} == {'completed'} and {r['cache'] for r in rows} == {'miss', 'hit'}

    aid = first.json()['analysisId']
    assert json.loads(client.get(f'/api/analysis/grounded-v2/{aid}/export?format=json').text)['methods'].keys() == result['methods'].keys()
    assert client.get(f'/api/analysis/grounded-v2/{aid}/export?format=csv').text.startswith('metric,direction,q_learning')
    assert 'không phải bằng chứng luận văn' in client.get(f'/api/analysis/grounded-v2/{aid}/export?format=md').text
    assert client.get(f'/api/analysis/grounded-v2/{aid}/export?format=exe').status_code == 422

    evidence = client.get('/api/research/rl-final-results')
    assert evidence.status_code == 200 and evidence.json()['metadata']['qRetrained'] is False


def test_past_results_stay_readable_while_new_analyses_are_blocked(flow, monkeypatch):
    """A wrong config hash stops new work; it does not destroy or hide finished runs."""
    client, trainings, tmp = flow
    dataset_id = post_zip(client, synthetic_zip(tmp / 'synthetic.zip')).json()['id']
    endpoints = client.get(f'/api/analysis/grounded-v2/datasets/{dataset_id}/endpoints').json()
    names = {n['name'].split('@')[0].lower(): n['id'] for n in endpoints['nodes']}
    body = {'datasetId': dataset_id, 'entry': names['entry'], 'target': names['target'], 'goalMode': 'MEMBERSHIP_REACHED'}
    aid = client.post('/api/analysis/grounded-v2', json=body).json()['analysisId']

    def refuse(_root=None):
        from rladpath.experiment_v2 import grounded_release_lock as lock
        raise lock.ReleaseIntegrityError([{'file': ga.C5_FREEZE, 'expected': 'e' * 64, 'actual': 'f' * 64}])
    monkeypatch.setattr(gapi.release_lock, 'verify_config', refuse)
    blocked = client.post('/api/analysis/grounded-v2', json=body)
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'GROUNDED_CONFIG_INTEGRITY_MISMATCH'
    assert client.get(f'/api/analysis/grounded-v2/{aid}').json()['status'] == 'completed'
    assert len(client.get('/api/analysis/grounded-v2/history').json()['analyses']) == 1
    assert len(trainings) == 1
