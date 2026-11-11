"""Worker preserves no-path outcomes and writes atomic result records."""
import json
import pytest
from rladpath.api import grounded_v4_worker
from rladpath.api.grounded_v4_api import _object_digest


def test_worker_keeps_no_path_as_valid_status(tmp_path,monkeypatch):
    loaded={'users':[]}; dataset=tmp_path/'dataset.json'
    dataset.write_text(json.dumps({'datasetSha256':'a'*64,'loadedSha256':_object_digest(loaded),'loaded':loaded}))
    request={'dataset_id':'a'*64,'dataset_path':str(dataset),'entry':'u','target':'g','cache_key':'b'*64}
    monkeypatch.setattr(grounded_v4_worker,'facts_from_sharphound',lambda data:object())
    monkeypatch.setattr(grounded_v4_worker,'analyze_demo',lambda *a,**k:{'status':'no_path_within_horizon','task':{'horizon_limit':8}})
    result=grounded_v4_worker.execute(request,tmp_path)
    assert result['status']=='no_path_within_horizon'
    assert json.loads((tmp_path/'result.json').read_text())['status']=='no_path_within_horizon'
    assert not (tmp_path/'error.json').exists()


def test_worker_rejects_changed_config_before_analysis(tmp_path,monkeypatch):
    loaded={'users':[]}; dataset=tmp_path/'dataset.json'
    dataset.write_text(json.dumps({'datasetSha256':'a'*64,'loadedSha256':_object_digest(loaded),'loaded':loaded}))
    request={'dataset_id':'a'*64,'dataset_path':str(dataset),'entry':'u','target':'g','cache_key':'b'*64,'config_sha256':'0'*64}
    monkeypatch.setattr(grounded_v4_worker,'analyze_demo',lambda *a,**k:pytest.fail('analysis must not run'))
    with pytest.raises(ValueError,match='config'):grounded_v4_worker.execute(request,tmp_path)


def test_worker_executes_synthetic_model_with_short_fixture_budget(tmp_path,monkeypatch):
    import yaml
    from test_goal_a_v4_gpo import S,make_base
    from rladpath.paths import CODE_ROOT
    config=yaml.safe_load((CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
    config['episodes']=10   # no longer read by the worker (the budget is the Q-policy contract's); kept unchanged
    (tmp_path/'configs').mkdir()
    (tmp_path/'configs/grounded_v2_c5_freeze.yaml').write_text(yaml.safe_dump(config))
    loaded={'users':[]};dataset=tmp_path/'dataset.json'
    dataset.write_text(json.dumps({'datasetSha256':'a'*64,'loadedSha256':_object_digest(loaded),'loaded':loaded}))
    request={'dataset_id':'a'*64,'dataset_path':str(dataset),'entry':S['entry'],'target':S['target'],'cache_key':'b'*64}
    monkeypatch.setattr(grounded_v4_worker,'CODE_ROOT',tmp_path)
    monkeypatch.setattr(grounded_v4_worker,'facts_from_sharphound',lambda data:make_base().gpo_facts)
    # short fixture budget: the worker reads the episode budget from the Q-policy contract (t2_engineering_release_v1)
    monkeypatch.setattr(grounded_v4_worker.demo_analysis,'demo_episodes',lambda contract=None:10)
    result=grounded_v4_worker.execute(request,tmp_path)
    assert result['status']=='complete' and result['full_witness_replay'] is True
    assert result['episodes']==10 and len(result['q_sha256'])==64
    assert (tmp_path/'result.sha256.json').is_file()


def test_progress_write_survives_a_concurrent_reader_holding_the_file(tmp_path):
    """UAT 2026-11-09: a status poll that had progress.json open made os.replace fail (WinError 5) and killed a worker."""
    import threading
    import time
    from rladpath.api import grounded_v4_api
    target=tmp_path/'progress.json'
    grounded_v4_api._write_json(target,{'stage':'training'})
    handle=open(target,encoding='utf8')            # a reader holds the file, as the status endpoint does
    threading.Timer(.2,handle.close).start()
    started=time.monotonic()
    grounded_v4_api._write_json(target,{'stage':'evaluation'})
    assert json.loads(target.read_text(encoding='utf8'))=={'stage':'evaluation'} and time.monotonic()-started<2
    assert not list(tmp_path.glob('.progress.json*.tmp'))


def test_progress_write_gives_up_cleanly_when_the_target_stays_locked(tmp_path,monkeypatch):
    from rladpath.api import grounded_v4_api
    calls=[]
    def denied(src,dst):
        calls.append(1);raise PermissionError(5,'Access is denied')
    monkeypatch.setattr(grounded_v4_api.os,'replace',denied)
    monkeypatch.setattr(grounded_v4_api.time,'sleep',lambda s:None)
    with pytest.raises(PermissionError):
        grounded_v4_api._write_json(tmp_path/'progress.json',{'stage':'x'})
    assert len(calls)==80 and not list(tmp_path.glob('*.tmp'))
