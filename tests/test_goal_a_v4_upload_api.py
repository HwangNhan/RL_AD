"""Synthetic in-memory ZIP intake does not require the research lock."""
import asyncio
import pytest
from fastapi import HTTPException, Request

from rladpath.api import grounded_v4_api
from test_goal_a_v4_upload_intake import make_zip


def test_upload_registers_hash_identity_without_research_lock(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    body=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    assert len(body['datasetId'])==64 and body['datasetSha256']==body['datasetId']
    second=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    assert second['datasetId']==body['datasetId']
    assert grounded_v4_api.endpoints(body['datasetId'])['datasetId']==body['datasetId']


def test_v4_dataset_registry_lists_uploaded_datasets_for_unified_page(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    rows=grounded_v4_api.datasets()['datasets']
    assert rows==[{'datasetId':admitted['datasetId'],'datasetSha256':admitted['datasetId'],
                  'counts':admitted['counts'],'mode':'upload'}]


def test_v4_dataset_delete_is_recoverable(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    removed=grounded_v4_api.delete_dataset(admitted['datasetId'])
    assert removed['restorable'] is True and grounded_v4_api.datasets()['datasets']==[]
    restored=grounded_v4_api.restore_dataset(removed['transactionId'])
    assert restored=={'datasetId':admitted['datasetId'],'restored':True}
    assert grounded_v4_api.datasets()['datasets'][0]['datasetId']==admitted['datasetId']


def test_v4_dataset_in_use_cannot_be_deleted(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    job=tmp_path/'jobs'/('a'*32);job.mkdir(parents=True)
    grounded_v4_api._write_json(job/'request.json',{'dataset_id':admitted['datasetId']})
    with pytest.raises(HTTPException) as error:grounded_v4_api.delete_dataset(admitted['datasetId'])
    assert error.value.status_code==409 and error.value.detail['code']=='dataset_in_use'


def test_invalid_upload_is_stable_422(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    with pytest.raises(HTTPException) as e:
        asyncio.run(grounded_v4_api.upload(_request(b'broken')))
    assert e.value.status_code==422 and e.value.detail['code']=='invalid_zip'


def _request(payload):
    async def receive():return {'type':'http.request','body':payload,'more_body':False}
    return Request({'type':'http','method':'POST','path':'/','headers':[(b'content-type',b'application/zip')]},receive)


def test_application_registers_v4_upload_route():
    from rladpath.api.service import app
    assert any(route.path=='/api/analysis/grounded-v4/upload' for route in app.routes)


def test_task_cache_identity_separates_uploads_and_entry():
    from rladpath.api.grounded_v4_api import make_cache_identity
    common={'dataset_sha256':'a'*64,'entry':'u','target':'g','config_sha256':'b'*64,'source_sha256':'c'*64}
    assert make_cache_identity(**common)==make_cache_identity(**common)
    assert make_cache_identity(**common)!=make_cache_identity(**{**common,'entry':'other'})
    assert make_cache_identity(**common)!=make_cache_identity(**{**common,'dataset_sha256':'d'*64})


def test_dataset_corruption_is_not_accepted(tmp_path,monkeypatch):
    import json
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    body=asyncio.run(grounded_v4_api.upload(_request(make_zip())))
    path=tmp_path/'datasets'/(body['datasetId']+'.json')
    record=json.loads(path.read_text()); record['loaded']['users'].append({'ObjectIdentifier':'tampered','Properties':{}})
    path.write_text(json.dumps(record))
    with pytest.raises(HTTPException) as error:grounded_v4_api.endpoints(body['datasetId'])
    assert error.value.status_code==422 and error.value.detail['code']=='dataset_corrupt'


def test_start_job_uses_isolated_v4_cache_and_frozen_parameters(tmp_path,monkeypatch):
    import json
    from test_goal_a_v4_gpo import S,make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    monkeypatch.setattr(grounded_v4_api,'_spawn_worker',lambda directory:None)
    result=grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['entry'],target=S['target']))
    assert result['status']=='queued' and len(result['analysisId'])==32
    request=json.loads((tmp_path/'jobs'/result['analysisId']/'request.json').read_text())
    # episodes = the Q-policy contract's budget (T2 production 200,000; t2_engineering_release_v1), not a fixed 50,000
    assert request['manifest_seed']==20261104 and request['episodes']==grounded_v4_api.qp.training_contract(grounded_v4_api.Q_POLICY_CONTRACT)['episodes']==200000
    assert request['selection_mode']=='manual'
    assert str(tmp_path) in request['dataset_path']


def test_start_job_records_automatic_selection_mode(tmp_path,monkeypatch):
    import json
    from test_goal_a_v4_gpo import S,make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    monkeypatch.setattr(grounded_v4_api,'_spawn_worker',lambda directory:None)
    req=grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['entry'],target=S['target'],selectionMode='auto',
                                     selectionProfile='GPO_PROFILE',selectorVersion='goal-a-v4-topology-selector-v1')
    result=grounded_v4_api.start_job(req)
    request=json.loads((tmp_path/'jobs'/result['analysisId']/'request.json').read_text())
    assert request['selection_mode']=='auto'
    identity=grounded_v4_api._task_identity(tmp_path/'jobs'/result['analysisId'])
    assert identity['selectionMode']=='auto' and identity['selectionProfile']=='GPO_PROFILE'


def _patched_start(tmp_path,monkeypatch):
    from test_goal_a_v4_gpo import make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    monkeypatch.setattr(grounded_v4_api,'_WORKERS',{})
    spawned=[]
    monkeypatch.setattr(grounded_v4_api,'_spawn_worker',lambda directory:spawned.append(directory.name))
    return spawned


@pytest.mark.parametrize('pair,status,reason',[('host','no_path_within_horizon','search_completed_without_witness'),
                                                ('user','goal_already_satisfied','goal_holds_in_initial_state')])
def test_start_job_refuses_a_pair_without_a_path_learning_task(tmp_path,monkeypatch,pair,status,reason):
    from test_goal_a_v4_gpo import S
    spawned=_patched_start(tmp_path,monkeypatch)
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S[pair],target=S['target']))
    detail=error.value.detail
    assert error.value.status_code==409 and detail['code']=='task_not_trainable' and detail['trainingStarted'] is False
    assert (detail['taskStatus'],detail['reasonCode'],detail['horizon'])==(status,reason,8)
    assert detail['entry']==S[pair] and detail['target']==S['target'] and detail['searchedStates']>=1
    assert spawned==[] and not (tmp_path/'jobs').exists()   # no worker, no job folder, nothing in history
    assert grounded_v4_api.history()=={'analyses':[]}


def test_start_job_refuses_an_inconclusive_pair(tmp_path,monkeypatch):
    from rladpath.env.goal_a_v3.model import SpaceExplosion
    from test_goal_a_v4_gpo import S
    spawned=_patched_start(tmp_path,monkeypatch)
    def explode(base,horizon,**_):raise SpaceExplosion('v4 d* state limit exceeded: 999')
    monkeypatch.setattr(grounded_v4_api,'shortest_witness',explode)
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['entry'],target=S['target']))
    assert error.value.status_code==409 and error.value.detail['taskStatus']=='inconclusive'
    assert error.value.detail['reasonCode']=='state_limit_exceeded' and spawned==[] and not (tmp_path/'jobs').exists()


def test_start_job_refusal_does_not_serve_a_stored_cache_entry(tmp_path,monkeypatch):
    # Even if a (legacy) cache entry exists for a pair without a path, the pre-check answers first; nothing is copied.
    import hashlib
    from rladpath.paths import CODE_ROOT
    from test_goal_a_v4_gpo import S
    spawned=_patched_start(tmp_path,monkeypatch)
    config_sha=hashlib.sha256((CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml').read_bytes()).hexdigest()
    key=grounded_v4_api.make_cache_identity(dataset_sha256='a'*64,entry=S['host'],target=S['target'],config_sha256=config_sha,source_sha256='b'*64)
    legacy={'cache_key':key,'status':'no_path_within_horizon'}
    grounded_v4_api._write_json(tmp_path/'cache'/key/'result.json',legacy)
    grounded_v4_api._write_json(tmp_path/'cache'/key/'result.sha256.json',{'sha256':grounded_v4_api._object_digest(legacy)})
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['host'],target=S['target']))
    assert error.value.status_code==409 and spawned==[] and not (tmp_path/'jobs').exists()


def test_start_job_spawns_exactly_one_worker_for_a_reachable_pair(tmp_path,monkeypatch):
    from test_goal_a_v4_gpo import S
    spawned=_patched_start(tmp_path,monkeypatch)
    result=grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['entry'],target=S['target']))
    assert result['status']=='queued' and result['cache']=='miss' and spawned==[result['analysisId']]


def test_v4_task_survey_returns_per_pair_rows_and_recomputes_an_old_schema_cache(tmp_path,monkeypatch):
    from test_goal_a_v4_gpo import make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    old={'selectorVersion':grounded_v4_api.SELECTOR_VERSION,'datasetSha256':'a'*64,'summary':{},'recommended':None}  # pre-v2 cache
    grounded_v4_api._write_json(tmp_path/'surveys'/('a'*64)/('b'*64+'.json'),old)
    value=grounded_v4_api.task_survey('a'*64)
    assert value['surveySchema']==grounded_v4_api.SURVEY_SCHEMA and len(value['pairs'])==3
    assert value['summary']['statusCounts']=={'reachable':1,'no_path_within_horizon':1,'goal_already_satisfied':1,'inconclusive':0}
    assert grounded_v4_api.task_survey('a'*64)==value


def test_v4_task_survey_is_cached_and_declares_c5_contract(tmp_path,monkeypatch):
    from test_goal_a_v4_gpo import make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    first=grounded_v4_api.task_survey('a'*64)
    assert first['usesQTableOrOutcomes'] is False
    assert first['contract']['reward']=='C5 frozen' and first['contract']['profile']=='FULL_PROFILE'
    monkeypatch.setattr(grounded_v4_api,'survey_tasks',lambda facts:(_ for _ in ()).throw(AssertionError('cache missed')))
    assert grounded_v4_api.task_survey('a'*64)==first


def test_result_without_successful_exit_is_not_completed(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    job='a'*32;folder=tmp_path/'jobs'/job;folder.mkdir(parents=True)
    result={'status':'complete'}
    grounded_v4_api._write_json(folder/'result.json',result)
    grounded_v4_api._write_json(folder/'result.sha256.json',{'sha256':grounded_v4_api._object_digest(result)})
    grounded_v4_api._write_json(folder/'progress.json',{'stage':'complete'})
    assert grounded_v4_api.status(job)['status']=='interrupted'


def test_history_is_ordered_by_start_time_not_random_id(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    for job,started in [('f'*32,'2026-01-01T00:00:00+00:00'),('a'*32,'2026-02-01T00:00:00+00:00')]:
        folder=tmp_path/'jobs'/job;folder.mkdir(parents=True)
        grounded_v4_api._write_json(folder/'request.json',{'started':started})
        grounded_v4_api._write_json(folder/'progress.json',{'stage':'queued'})
    assert [r['analysisId'] for r in grounded_v4_api.history()['analyses']]==['a'*32,'f'*32]


def test_terminal_v4_history_can_be_soft_deleted(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    job='a'*32;folder=tmp_path/'jobs'/job;folder.mkdir(parents=True)
    result={'status':'complete','cache_key':'k'}
    grounded_v4_api._write_json(folder/'request.json',{'started':'2026-01-01T00:00:00+00:00'})
    grounded_v4_api._write_json(folder/'result.json',result)
    grounded_v4_api._write_json(folder/'result.sha256.json',{'sha256':grounded_v4_api._object_digest(result)})
    grounded_v4_api._write_json(folder/'progress.json',{'stage':'complete','cache':'hit'})
    removed=grounded_v4_api.delete_history(job)
    assert removed['deleted'] is True and removed['restorable'] is True
    assert not folder.exists() and (tmp_path/'trash'/'history'/removed['transactionId']/'result.json').is_file()
    assert grounded_v4_api.history()['analyses']==[]


def test_running_v4_history_cannot_be_deleted(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_active_processes',lambda:[job])
    job='b'*32;folder=tmp_path/'jobs'/job;folder.mkdir(parents=True)
    grounded_v4_api._write_json(folder/'request.json',{'started':'2026-01-01T00:00:00+00:00'})
    grounded_v4_api._write_json(folder/'progress.json',{'stage':'training'})
    with pytest.raises(HTTPException) as error:grounded_v4_api.delete_history(job)
    assert error.value.status_code==409 and error.value.detail['code']=='analysis_in_progress'


def test_in_memory_collector_zip_admits_new_synthetic_graph(tmp_path,monkeypatch):
    import io,json,zipfile
    from pathlib import Path
    from rladpath.env.goal_a_v3.facts import research_loaded_data
    from rladpath.env.goal_a_v4.topology_ingest import topology_from_adsynth
    root=Path(__file__).resolve().parents[1]; path=root/'datasets/ad_final_adsynth_v1.jsonl'
    metadata=json.loads((root/'outputs/review3/rl_goal_a_v4_gpo_final/final_candidate_3_metadata.json').read_text())
    loaded,_=research_loaded_data(path);top=topology_from_adsynth(path)
    objects={obj['ObjectIdentifier']:obj for rows in loaded.values() for obj in rows}
    for parent,child in top.contains:
        if parent in objects and child in objects:objects[parent].setdefault('ChildObjects',[]).append({'ObjectIdentifier':child,'ObjectType':'Unknown'})
    for gpo,parent,*tail in top.links:
        if parent in objects and gpo in objects:objects[parent].setdefault('Links',[]).append({'GUID':gpo,'IsEnforced':tail[0]})
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for kind in ('users','groups','computers','domains','gpos','ous','containers'):
            rows=loaded[kind];archive.writestr('synthetic_'+kind+'.json',json.dumps({'meta':{'type':kind,'version':5,'count':len(rows)},'data':rows}))
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(buffer.getvalue())))
    endpoints=grounded_v4_api.endpoints(admitted['datasetId'])
    assert metadata['target'] in endpoints['targets']
    assert metadata['gpo_entries'][0] in endpoints['entries']
    assert endpoints['counts']['gpos']>0 and endpoints['counts']['ous']>0


def test_shutdown_terminates_only_tracked_workers(tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    job='b'*32;folder=tmp_path/'jobs'/job;folder.mkdir(parents=True)
    class Process:
        pid=123
        def __init__(self):self.terminated=False
        def poll(self):return None if not self.terminated else 0
        def terminate(self):self.terminated=True
        def wait(self,timeout=None):return 0
    proc=Process();monkeypatch.setattr(grounded_v4_api,'_WORKERS',{job:proc})
    grounded_v4_api.stop_workers_on_shutdown()
    assert proc.terminated and (folder/'termination.json').exists()


def test_completed_cache_history_and_exports_survive_process_state_reset(tmp_path,monkeypatch):
    import hashlib
    from rladpath.paths import CODE_ROOT
    from test_goal_a_v4_gpo import S,make_base
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    monkeypatch.setattr(grounded_v4_api,'_read_dataset',lambda dataset:{'loaded':{}})
    monkeypatch.setattr(grounded_v4_api,'facts_from_sharphound',lambda loaded:make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api,'_source_digest',lambda:'b'*64)
    monkeypatch.setattr(grounded_v4_api,'_WORKERS',{})
    config_sha=hashlib.sha256((CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml').read_bytes()).hexdigest()
    key=grounded_v4_api.make_cache_identity(dataset_sha256='a'*64,entry=S['entry'],target=S['target'],config_sha256=config_sha,source_sha256='b'*64)
    # a cache entry of the current demo contract (fixed H=8); entries without it fail closed (test_goal_a_v4_demo_fixed_h8)
    cached={'cache_key':key,'status':'complete','horizon':8,'demo_contract_version':grounded_v4_api.DEMO_CONTRACT_VERSION,'method_set_contract':grounded_v4_api.METHOD_SET_CONTRACT,'q_policy_contract':grounded_v4_api.Q_POLICY_CONTRACT,'verification_contract':grounded_v4_api.VERIFICATION_CONTRACT,'choke_verification':{'verificationContract':grounded_v4_api.VERIFICATION_CONTRACT,'horizon':8},'witness':['edge'],'actions':{'edge':{'id':'edge','type':'ADD_MEMBER','source':'u','target':'g','capability':'AddMember'}}}
    folder=tmp_path/'cache'/key
    grounded_v4_api._write_json(folder/'result.json',cached)
    grounded_v4_api._write_json(folder/'result.sha256.json',{'sha256':grounded_v4_api._object_digest(cached)})
    monkeypatch.setattr(grounded_v4_api,'_spawn_worker',lambda directory:pytest.fail('cache hit must not spawn'))
    row=grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a'*64,entry=S['entry'],target=S['target']))
    assert row['cache']=='hit' and grounded_v4_api.status(row['analysisId'])['status']=='completed'
    assert grounded_v4_api.history()['analyses'][0]['analysisId']==row['analysisId']
    assert grounded_v4_api.export(row['analysisId'],'json')['witness']==['edge']
    assert b'ADD_MEMBER' in grounded_v4_api.export(row['analysisId'],'csv').body
    assert b'Uploaded task' in grounded_v4_api.export(row['analysisId'],'md').body
