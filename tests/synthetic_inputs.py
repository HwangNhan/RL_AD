"""Construct minimal synthetic inputs on demand, exclusively in caller-owned test temp dirs."""
import json
from pathlib import Path
import yaml
from rladpath.data.manifest import generate_manifest
from rladpath.actions.action_model import get_stable_action_id


def make_inputs(root, kind='toy'):
    root=Path(root); directory=root/'datasets'/kind/'json'
    directory.mkdir(parents=True,exist_ok=True)
    data={key:[] for key in ('users','groups','computers','domains','gpos','ous','containers')}
    def obj(sid,name=None,**fields):
        return {'ObjectIdentifier':sid,'Properties':{'name':name or sid},**fields}
    def ace(sid,right='GenericAll'):return {'PrincipalSID':sid,'RightName':right}
    if kind=='toy':
        data['users']=[obj('S-1-User1','USER1'),obj('S-1-User2','USER2')]
        data['groups']=[obj('S-1-Group1','GROUP1',Members=[{'ObjectIdentifier':'S-1-User1'}])]
        data['computers']=[obj('S-1-Comp1','COMP1',LocalGroups=[{'Name':'Administrators','ObjectIdentifier':'S-1-Comp1-544','Results':[{'ObjectIdentifier':'S-1-Group1'}]}],Aces=[ace('S-1-User2')])]
        data['domains']=[obj('S-1-Domain1','DOMAIN1',Aces=[ace('S-1-Comp1',r) for r in ('GetChanges','GetChangesAll')])]
        identity='TOYGRAPH';prefix='1'
        scenario={'name':'TOY-01','dataset_id':identity,'entry_node':'USER1','target_node':'DOMAIN1',
                  'goal_mode':'OBJECT_CONTROL','expected_reachable':True,'status':'toy_fixture',
                  'expected_actions':[{'type':'DIRECTORY_REPLICATION_ACCESS','source':'S-1-Comp1','target':'S-1-Domain1','capability':'GetChanges+GetChangesAll'}]}
    elif kind=='mock_negative':
        identity='A2_MOCK_NEGATIVE';prefix='2'
        data['users']=[obj('S-2-User1','ISOLATED_USER')];data['domains']=[obj('S-2-Domain1','TARGET_DOMAIN')]
        scenario={'name':'A2','dataset_id':identity,'entry_node':'ISOLATED_USER','target_node':'TARGET_DOMAIN','goal_mode':'OBJECT_CONTROL','status':'negative_test','expected_reachable':False,'expected_actions':[]}
    elif kind=='synthetic_stealth':
        identity='SYNTHETIC_STEALTH';prefix='synthetic'
        for sid,parent in [('S',None),('A','S'),('B','S'),('C','B'),('D','S'),('T',None)]:
            row=obj(sid,'SYNTHETIC_'+sid,Aces=[ace(p) for p in (['A','C'] if sid=='T' else [parent] if parent else [])])
            row['Properties']['enabled']=True
            data['computers' if sid=='T' else 'users'].append(row)
        scenario={'name':'SYNTHETIC-STEALTH-CHOICE','dataset_id':identity,'entry_node':'S','target_node':'T','goal_mode':'OBJECT_CONTROL','status':'toy_fixture','expected_reachable':True,'require_expected_actions_on_path':False,'expected_actions':[]}
    else:raise ValueError(kind)
    for key,rows in data.items():(directory/f'{prefix}_{key}.json').write_text(json.dumps({'data':rows}),encoding='utf-8')
    if not (directory/'manifest.json').exists():generate_manifest(directory)
    config={'dataset_id':identity,'stage':'ToyGraph','dataset_dir':str(directory),'manifest':str(directory/'manifest.json'),
            'output_dir':str(root/'outputs'),'collection_status':'synthetic_fixture','visibility':'internal','ui_export':False}
    config_path=root/'configs/datasets'/f'{kind}.yaml';config_path.parent.mkdir(parents=True,exist_ok=True)
    scenario_path=root/'configs/scenarios'/f'{kind}.yaml';scenario_path.parent.mkdir(parents=True,exist_ok=True)
    config_path.write_text(yaml.safe_dump(config));scenario_path.write_text(yaml.safe_dump(scenario))
    if kind=='synthetic_stealth':
        risk={'schema_version':1,'profile_id':'synthetic-stealth-v1','status':'synthetic_fixture','allowed_dataset_ids':[identity],
              'parameter_source':'Constructed controlled experiment; no empirical detection or exploit measurements','assumption':'independent_stationary_actions',
              'weights':{'effort':1,'detection':20,'goal_value':100,'failure_penalty':100},
              'by_type':{'CONTROL_OBJECT':{'success_probability':1,'detection_probability':.01,'effort':1}},
              'by_action':{get_stable_action_id(a,b,'CONTROL_OBJECT','GenericAll'):{'success_probability':1,'detection_probability':.4,'effort':1} for a,b in [('S','A'),('A','T')]}}
        risk_path=root/'configs/risk/synthetic_stealth.yaml';risk_path.parent.mkdir(parents=True,exist_ok=True);risk_path.write_text(yaml.safe_dump(risk))
    return config_path,scenario_path,directory


def make_export(root):
    """Exercise CLI and exporter with generated inputs under one temporary registry."""
    import subprocess
    import sys
    from scripts.export_ui_results import export_results
    root=Path(root)
    config_path,scenario_path,_=make_inputs(root)
    config=yaml.safe_load(config_path.read_text());config['ui_export']=True
    config_path.write_text(yaml.safe_dump(config))
    result=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'run_pipeline.py'),
        'all','--dataset-config',str(config_path),'--scenario-file',str(scenario_path),'--seed','42'],
        capture_output=True,text=True,timeout=60)
    assert result.returncode==0,result.stderr
    asset=root/'frontend/public/data/a1_results.json';asset.parent.mkdir(parents=True)
    asset.write_text(json.dumps(export_results(root)),encoding='utf-8')
    return root


def install_api_inputs(root, monkeypatch, api):
    """Use real discovery and subprocess jobs in an isolated, generated test workspace."""
    import shutil
    root=Path(root)
    make_inputs(root,'synthetic_stealth')
    source=Path(__file__).resolve().parents[1]
    shutil.copyfile(source/'run_pipeline.py',root/'run_pipeline.py')
    shutil.copytree(source/'src',root/'src',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    monkeypatch.setattr(api,'ROOT',root)
    monkeypatch.setattr(api,'CONFIG_DATASETS_DIR',root/'configs/datasets')
    monkeypatch.setattr(api,'JOBS_DIR',root/'jobs')
