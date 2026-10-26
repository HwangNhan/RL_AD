"""Current registry, fresh export context and independent intervention regressions."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import yaml

from rladpath.api import service as api
from scripts.export_ui_results import export_results
from rladpath.analysis import analyze
from test_security_scoped_remediation import security_fixture

ROOT=Path(__file__).resolve().parents[1]


V2_IDS={'A3_REAL_V2_ACL_BASELINE','A3_REAL_V2_ACL_ABUSE','A3_REAL_V2_ACL_RESTORED',
        'A3_REAL_V2_KERBEROAST_BASELINE','A3_REAL_V2_KERBEROAST_ENABLED','A3_REAL_V2_KERBEROAST_RESTORED'}


def test_active_registry_contains_v2_snapshots_and_no_fixture_or_history():
    rows=api.list_datasets()
    uploads=[row for row in rows if row.get('maturityStage')=='AD_SNAPSHOT']
    assert all(row['validationStatus'] in ('validated_pending_review','verified') and row['role']=='standalone'
               for row in uploads)
    a3=[row for row in rows if row.get('maturityStage')=='A3']
    assert {row['id'] for row in a3}==V2_IDS
    assert all(row.get('status')!='unavailable' for row in a3)
    configs=[yaml.safe_load(p.read_text()) for p in (ROOT/'configs/datasets').glob('*.yaml')]
    assert {c['dataset_id'] for c in configs if c['stage']=='A3'}==V2_IDS
    assert all((ROOT/c['dataset_dir']).is_dir() and (ROOT/c['manifest']).is_file() for c in configs)


def test_legacy_a3_configs_are_archived_metadata_only():
    archive=ROOT/'configs/archive/legacy_a3_20261018'
    legacy=[yaml.safe_load(p.read_text()) for p in sorted(archive.glob('*.yaml'))]
    assert len(legacy)==4 and (archive/'README.md').is_file()
    assert {c['snapshot_role'] for c in legacy}=={'baseline','acl_abuse','kerberoast','restored'}
    active={p.stem for p in (ROOT/'configs/datasets').glob('*.yaml')}
    assert not active&{c['dataset_id'] for c in legacy}
    assert all(not (ROOT/c['dataset_dir']).exists() for c in legacy)  # backing bytes are not in the workspace


def test_registered_task_defaults_match_the_current_verification_profile():
    config=yaml.safe_load((ROOT/'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml').read_text())
    task=api.get_scenarios(config['dataset_id'])[0]
    assert task['defaultParameters']=={'seed':42,'episodes':30,'maxSteps':10}


def export_workspace(tmp_path):
    root=tmp_path/'export';folder=root/'configs/datasets';folder.mkdir(parents=True)
    scenarios=root/'configs/scenarios';scenarios.mkdir()
    config=yaml.safe_load((ROOT/'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml').read_text())
    config.update(ui_export=True,ui_scenario_id='a3_real_v2_acl_addmember',ui_max_steps=10,ui_gamma=.9)
    config.pop('ui_run_id',None)
    config.pop('ui_analysis_run_id',None)
    for field in ('dataset_dir','manifest','baseline_dir'):
        if field in config:config[field]=str(ROOT/config[field])
    config['output_dir']=str(root/'outputs')
    path=folder/'acl.yaml';path.write_text(yaml.safe_dump(config))
    shutil.copyfile(ROOT/'configs/scenarios/a3_real_v2_acl_addmember.yaml',scenarios/'acl.yaml')
    result=subprocess.run([sys.executable,str(ROOT/'run_pipeline.py'),'all','--dataset-config',str(path),
        '--scenario-file',str(scenarios/'acl.yaml'),'--episodes','2','--max-steps','10','--output-dir',str(root/'outputs')],
        capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    metadata=next((root/'outputs').rglob('run_metadata.json'))
    return root,path,metadata


def test_real_a3_catalog_can_export_actor_and_holder_semantics(tmp_path):
    root,_,_=export_workspace(tmp_path)
    result=export_results(root)
    assert len(result['runs'])==1
    run=result['runs'][0]
    assert run['path']['goal_mode']=='MEMBERSHIP_REACHED'
    assert run['metadata']['goal_spec']['membership_mode']=='direct'
    assert run['metadata']['entry_node']==run['path']['entry_node']
    assert any(a.get('permission_holder') for a in run['actions'] if a['type']=='ADD_MEMBER')


def test_export_does_not_attach_analysis_with_different_goal_or_horizon(tmp_path):
    root,_,metadata=export_workspace(tmp_path)
    saved=json.loads(metadata.read_text());folder=Path(saved['dataset_dir'])
    wrong=metadata.parent.parent/'wrong_analysis';wrong.mkdir()
    altered={**saved,'command':'analyze','timestamp':'9999-01-01T00:00:00Z','max_steps':99,
             'goal_spec':{**saved['goal_spec'],'membership_mode':'effective'}}
    (wrong/'run_metadata.json').write_text(json.dumps(altered))
    (wrong/'analysis_report.json').write_text(json.dumps({'marker':'wrong goal'}))
    run=export_results(root)['runs'][0]
    assert 'analysis' not in run


def test_pinned_run_prevents_newer_history_from_replacing_current_results(tmp_path):
    root,path,metadata=export_workspace(tmp_path)
    saved=json.loads(metadata.read_text());config=yaml.safe_load(path.read_text())
    config['ui_run_id']=saved['run_id'];path.write_text(yaml.safe_dump(config))
    wrong=metadata.parent.parent/'unrelated_history';shutil.copytree(metadata.parent,wrong)
    altered={**saved,'run_id':'other-run','timestamp':'9999-01-01T00:00:00Z'}
    (wrong/'run_metadata.json').write_text(json.dumps(altered))
    assert export_results(root)['runs'][0]['metadata']['run_id']==saved['run_id']


def test_action_and_permission_aliases_are_one_independent_intervention():
    report=analyze(security_fixture('independent'),seeds=[42],episodes=5,remediation_limit=100)
    changes=[json.dumps(row['change'],sort_keys=True) for row in report['remediation']]
    assert len(changes)==len(set(changes))
    assert any(len(row['equivalent_candidate_ids'])>1 for row in report['remediation'])


def test_analysis_reward_profile_matches_the_api_request_contract():
    report=analyze(security_fixture('independent'),seeds=[42],episodes=2,remediation_limit=0)
    assert report['reward_profile']=='R1'
    assert report['reward_configuration_version']=='R1-v1'
