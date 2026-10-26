"""Relocation and collector facts through the real HTTP/importer/job pipeline."""
import json
import shutil
from pathlib import Path
import pytest
import yaml
from snapshot_test_support import payloads, make_zip
from test_upload_workflow import live_client, upload, task, wait_job, synthetic_zip
from rladpath.api import service as api


def configure(monkeypatch, root):
    monkeypatch.setattr(api,'ROOT',root)
    for attr,relative in [('CONFIG_DATASETS_DIR','configs/datasets'),('UPLOADS_DIR','outputs/uploads'),
                          ('TASKS_DIR','outputs/analysis_tasks'),('JOBS_DIR','outputs/api_jobs')]:
        monkeypatch.setattr(api,attr,root/relative)


@pytest.mark.parametrize('versions,expected,status', [(['2.6.0','2.6.0'],'2.6.0','consistent'),
    (['2.6.0','2.7.0'],None,'conflict'),([None,None],None,'unknown')])
def test_collector_metadata_preserves_sources(tmp_path,monkeypatch,versions,expected,status):
    configure(monkeypatch,tmp_path/'data')
    files=payloads()
    for name,version in zip(list(files)[:2],versions):
        document=json.loads(files[name]);document.setdefault('meta',{})['collectorversion']=version
        files[name]=json.dumps(document).encode()
    with live_client() as client:
        response=upload(client,make_zip(tmp_path/'metadata.zip',files))
        assert response.status_code==201,response.text
        row=response.json()
        assert row['collectorVersion']==expected
        assert row['collectorMetadata']['status']==status
        assert len(row['collectorMetadata']['sources'])==len(files)
        assert all('member' in item for item in row['collectorMetadata']['sources'])
        assert row['collection']['utc_started'] in (None,'unknown')


def test_upload_job_relocates_without_original_root(tmp_path_factory,monkeypatch):
    tmp_path=tmp_path_factory.mktemp('p')
    first=tmp_path/'a';second=tmp_path/'b';configure(monkeypatch,first)
    with live_client() as client:
        response=upload(client,synthetic_zip(tmp_path/'new.zip'))
        assert response.status_code==201,response.text
        identity=response.json()['id'];spec=task(client,identity).json()
        request={'datasetId':identity,'taskId':spec['id'],'algorithm':'analysis','maxSteps':10,'episodes':3}
        response=client.post('/api/training',json=request);assert response.status_code==202,response.text
        run_id=response.json()['run_id'];assert wait_job(client,run_id)['status']=='completed'
    config=yaml.safe_load((first/'configs/datasets'/f'{identity}.yaml').read_text())
    import gc, time
    gc.collect()
    for _ in range(20):
        try:
            first.rename(second)
            break
        except PermissionError:
            time.sleep(0.05)
            gc.collect()
    else:
        first.rename(second)
    configure(monkeypatch,second)
    monkeypatch.chdir(tmp_path)
    with live_client() as client:
        response=client.get(f'/api/datasets/{identity}');assert response.status_code==200,response.text
        assert client.get(f'/api/datasets/{identity}/tasks').json()[0]['id']==spec['id']
        assert client.get(f'/api/jobs/{run_id}/result').json()['artifacts']['analysis_report.json']['dataset_id']==identity
        model=client.get(f'/api/jobs/{run_id}/artifacts/q_table_seed_42.json')
        assert model.status_code==200 and json.loads(model.text)['entries']
        from rladpath.pipeline import load_q_table_model
        from rladpath.env.attack_path_env import AttackPathEnv
        from rladpath.agents.qlearning import QLearningAgent
        from rladpath.model_context import environment_context
        _,_,manifest,graph,actions=api.model(identity)
        env=AttackPathEnv(graph,actions,'U1','G1',10,'MEMBERSHIP_REACHED',spec['goal_spec'])
        expected={**environment_context(env),'dataset_id':identity,'scenario_id':spec['id'],
                  'dataset_checksums':manifest['integrity']['json_sha256'],'gamma':.9,
                  'reward_profile':'R1','reward_configuration_version':'R1-v1'}
        model_file=api.download_artifact(run_id,'q_table_seed_42.json').path
        agent=QLearningAgent(env);agent.q_table=load_q_table_model(model_file,env,expected_metadata=expected)
        before=dict(agent.q_table)
        assert agent.evaluate()['success'] and agent.q_table==before

        assert client.get(f'/api/jobs/{run_id}/artifacts/research_report.html').status_code==200
        response=client.post('/api/training',json=request);assert response.status_code==202,response.text
        assert wait_job(client,response.json()['run_id'])['status']=='completed'


def test_migration_dry_run_backup_idempotent_and_refuses_unknown_root(tmp_path):
    from rladpath.paths import migrate_registry
    root=tmp_path/'new';old=tmp_path/'old';registry=root/'configs/datasets';registry.mkdir(parents=True)
    for relative in ('input/data','output'):(root/relative).mkdir(parents=True)
    (root/'input/manifest.json').write_text('{}')
    (root/'input/upload.json').write_text('{}')
    config={'dataset_dir':str(old/'input/data'),'manifest':str(old/'input/manifest.json'),
            'output_dir':str(old/'output'),'upload_record':str(old/'input/upload.json')}
    path=registry/'uploaded.yaml';path.write_text(yaml.safe_dump(config));before=path.read_bytes()
    plan=migrate_registry(root,old)
    assert plan['changes'] and path.read_bytes()==before
    applied=migrate_registry(root,old,apply=True)
    assert Path(applied['backup']) .joinpath('configs/datasets/uploaded.yaml').read_bytes()==before
    assert yaml.safe_load(path.read_text())['dataset_dir']=='input/data'
    assert not migrate_registry(root,old,apply=True)['changes']
    path.write_text(yaml.safe_dump({**config,'manifest':str(tmp_path/'unrecognized/manifest.json')}))
    with pytest.raises(ValueError,match='outside recognized'):
        migrate_registry(root,old,apply=True)
