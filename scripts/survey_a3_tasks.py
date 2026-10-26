"""Bounded A3 task survey and snapshot-to-action explanation; never trains."""
import argparse,json,sys,hashlib
from pathlib import Path
import yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rladpath.paths import data_root
from rladpath.readiness import load_snapshot
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.scenarios import resolve_and_validate_goal_spec,validate_scenario
from rladpath.review2 import explain_actions,survey_task
from rladpath.reporting import write_csv


def run(output,root=None,max_tasks=16):
    root=Path(root or data_root());output=Path(output);output.mkdir(parents=True,exist_ok=True)
    if (output/'a3_task_survey.json').exists():raise ValueError('Choose new output; do not overwrite a survey')
    protocol={'selection':'Registered scenario endpoint/goal probes on every snapshot, then sorted unique action source/target/goal pairs; User entries only for derived tasks',
              'max_tasks_per_snapshot':max_tasks,'horizon':10,'max_states':2000,'max_seconds_per_search':1,'max_paths':25,
              'selection_before_training':True,'training_used':False}
    (output/'survey_protocol.json').write_text(json.dumps(protocol,indent=2))
    scenarios=[yaml.safe_load(p.read_text(encoding='utf-8')) for p in sorted((root/'configs/scenarios').glob('a3*.yaml'))]
    tasks=[];explanations=[]
    for config_path in sorted((root/'configs/datasets').glob('*.yaml')):
        raw=yaml.safe_load(config_path.read_text(encoding='utf-8'))
        if raw.get('stage')!='A3':continue
        config,manifest,data,graph,actions=load_snapshot(config_path,root)
        candidates=[]
        for scenario in scenarios:
            probe={**scenario,'dataset_id':config['dataset_id'],'expected_actions':[],'require_expected_actions_on_path':False}
            try:
                source,target=validate_scenario(probe,config['dataset_id'],graph,actions)
                candidates.append((source,target,probe.get('goal_mode','OBJECT_CONTROL'),probe.get('goal_spec',{}),'registered_scope_probe'))
            except ValueError:continue
        for aid,action in sorted(actions.items()):
            source,target=action['source'],action['target']
            if graph.nodes[source].get('type')!='User':continue
            mode='MEMBERSHIP_REACHED' if action['type']=='ADD_MEMBER' else 'TGS_ACQUIRED' if action['type']=='KERBEROAST' else 'OBJECT_CONTROL'
            candidates.append((source,target,mode,{},'action_derived'))
        seen=set();count=0
        for source,target,mode,spec,origin in candidates:
            key=(source,target,mode,json.dumps(spec,sort_keys=True))
            if key in seen:continue
            seen.add(key)
            if count>=max_tasks:break
            count+=1;identity=hashlib.sha256(repr((config['dataset_id'],key)).encode()).hexdigest()[:16]
            try:
                env=AttackPathEnv(graph,actions,source,target,10,mode,goal_spec=spec)
                row=survey_task(env);row.update(task_id=identity,origin=origin,dataset_id=config['dataset_id'],snapshot_role=config['snapshot_role'])
                tasks.append(row)
                if origin=='registered_scope_probe' and config['dataset_id'] in [s['dataset_id'] for s in scenarios if s.get('goal_mode')==mode]:
                    receipt=json.loads((Path(config['manifest']).parent/'metadata/import_report.json').read_text())
                    explanations.extend({'dataset_id':config['dataset_id'],'task_id':identity,**r} for r in explain_actions(env,directory=config['dataset_dir'],manifest=manifest,inventory=receipt['inventory']))
            except ValueError as exc:tasks.append({'task_id':identity,'dataset_id':config['dataset_id'],'classification':'unsupported_goal','reason':str(exc)})
    document={'protocol':protocol,'tasks':tasks}
    (output/'a3_task_survey.json').write_text(json.dumps(document,indent=2),encoding='utf-8')
    write_csv(output/'a3_task_survey.csv',tasks,['dataset_id','snapshot_role','task_id','classification','initial_legal_action_count','unique_successful_paths','alternative_path_count','bfs','dijkstra','resource_limits'])
    (output/'model_explanation.json').write_text(json.dumps(explanations,indent=2),encoding='utf-8')
    write_csv(output/'model_explanation.csv',explanations,list(explanations[0]) if explanations else ['action_id'])
    print('Tasks',len(tasks),'classes',{k:sum(r['classification']==k for r in tasks) for k in sorted({r['classification'] for r in tasks})})
    return document

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();run(args.output)
