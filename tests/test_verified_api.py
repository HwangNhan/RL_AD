import json
import pytest
from test_upload_workflow import live_client
from rladpath.api import service
from rladpath.artifact_integrity import publish_current


@pytest.fixture
def client():
    with live_client() as instance:
        yield instance


def test_verified_api_requires_valid_current_and_checks_download_scope(tmp_path, monkeypatch, client):
    monkeypatch.setattr(service, 'ROOT', tmp_path)
    assert client.get('/api/research/verified/current').status_code == 404
    root = tmp_path/'outputs/research_verified'
    run = root/'test_run'
    for directory in ('statistics','protocol','provenance','replay','reward'):
        (run/directory).mkdir(parents=True,exist_ok=True)
    summary = {'run_id':'test_run','metrics':[]}
    (run/'statistics/summary.json').write_text(json.dumps(summary))
    (run/'protocol/locked.json').write_text('{}')
    (run/'provenance/artifact_validation.json').write_text('{}')
    (run/'replay/validation.json').write_text('{}')
    (run/'reward/specification.json').write_text('{}')
    publish_current(root,'test_run')
    assert client.get('/api/research/verified/current').json() == summary
    assert client.get('/api/research/verified/test_run/artifact?path=statistics/summary.json').status_code == 200
    assert client.get('/api/research/verified/test_run/artifact?path=../../../../configs/datasets.yaml').status_code == 422
    (run/'statistics/summary.json').write_text('{}')
    assert client.get('/api/research/verified/current').status_code == 409


def _published_run(root, run_id='current_run'):
    run=root/run_id
    for directory in ('statistics','protocol','provenance','replay','reward'):
        (run/directory).mkdir(parents=True,exist_ok=True)
    (run/'statistics/summary.json').write_text(json.dumps({'run_id':run_id,'metrics':[]}))
    (run/'protocol/locked.json').write_text('{}')
    (run/'provenance/artifact_validation.json').write_text('{}')
    (run/'replay/validation.json').write_text('{}')
    (run/'reward/specification.json').write_text('{}')
    publish_current(root,run_id)
    return run


def test_verified_api_rejects_missing_manifest_and_stale_pointer(tmp_path,monkeypatch,client):
    monkeypatch.setattr(service,'ROOT',tmp_path)
    root=tmp_path/'outputs/research_verified';root.mkdir(parents=True)
    (root/'current.json').write_text(json.dumps({'schema_version':'rladpath.research-current-pointer.v1','run_id':'missing','validated':True}))
    assert client.get('/api/research/verified/current').status_code==409
    _published_run(root)
    (root/'current_run/artifact_manifest.json').unlink()
    assert client.get('/api/research/verified/current').status_code==409


def test_verified_api_rejects_hash_mismatch_and_superseded_download(tmp_path,monkeypatch,client):
    monkeypatch.setattr(service,'ROOT',tmp_path)
    root=tmp_path/'outputs/research_verified';root.mkdir(parents=True)
    run=_published_run(root)
    assert client.get('/api/research/verified/old_run/artifact?path=statistics/summary.json').status_code==410
    (run/'reward/specification.json').write_text('{"changed":true}')
    assert client.get('/api/research/verified/current').status_code==409
    assert client.get('/api/research/verified/current_run/artifact?path=statistics/summary.json').status_code==409
