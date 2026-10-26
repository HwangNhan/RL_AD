"""Fresh production runs for registered snapshots/tasks; no warm-start or new training algorithm."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rladpath.readiness import load_snapshot
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.pipeline import load_q_table_model
from rladpath.model_context import environment_context
from rladpath.data.manifest import compute_sha256
from rladpath.analysis import collection_equivalence
from rladpath.data.semantic_diff import compare_snapshots


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report-dir',type=Path,required=True)
    parser.add_argument('--config-dir',type=Path,default=ROOT/'configs/datasets')
    parser.add_argument('--seeds',type=int,nargs='+',default=[42,43,44])
    parser.add_argument('--episodes',type=int,default=30)
    parser.add_argument('--max-steps',type=int,default=10)
    args=parser.parse_args();out=args.report_dir.resolve();out.mkdir(parents=True,exist_ok=False)
    commands=[];records=[];snapshots={}
    scenarios=[(p,yaml.safe_load(p.read_text())) for p in (ROOT/'configs/scenarios').glob('*.yaml')]
    def run(command,config_path,config,scenario=None,seed=42,extra=()):
        argv=[sys.executable,str(ROOT/'run_pipeline.py'),command,'--dataset-config',str(config_path),
              '--episodes',str(args.episodes),'--max-steps',str(args.max_steps),'--seed',str(seed)]
        if scenario:argv+=['--scenario-file',str(scenario)]
        argv+=list(extra);start=perf_counter()
        result=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
        record={'command':argv,'exit_code':result.returncode,'seconds':perf_counter()-start}
        log=out/f'command_{len(commands):02}.log';log.write_text(result.stdout+result.stderr,encoding='utf-8')
        record['log']=str(log);commands.append(record)
        (out/'commands.json').write_text(json.dumps(commands,indent=2))
        if result.returncode:raise RuntimeError(result.stderr)
        matches=[p for p in config['output_dir'].rglob('run_metadata.json')
                 if json.loads(p.read_text()).get('command')==command and json.loads(p.read_text()).get('seed')==seed]
        selected=max(matches,key=lambda p:json.loads(p.read_text())['timestamp'])
        metadata=json.loads(selected.read_text());assert metadata['status']=='completed'
        return selected.parent,metadata
    for config_path in sorted(args.config_dir.glob('*.yaml')):
        config,manifest,data,graph,actions=load_snapshot(config_path,ROOT)
        raw=yaml.safe_load(config_path.read_text());tasks=[(p,s) for p,s in scenarios if s['dataset_id']==config['dataset_id']]
        snapshots[config.get('snapshot_role',config['dataset_id'])]=(config,manifest,data,graph,actions)
        row={'dataset_id':config['dataset_id'],'snapshot_role':config.get('snapshot_role'),
             'raw_records':sum(data.validated_counts.values()),'raw_counts':data.validated_counts,
             'unique_identifiers':len({obj['ObjectIdentifier'] for objects in data.values() for obj in objects}),
             'data_nodes':sum(d.get('type')!='Virtual' for _,d in graph.nodes(data=True)),
             'virtual_nodes':sum(d.get('type')=='Virtual' for _,d in graph.nodes(data=True)),
             'edges':graph.number_of_edges(),'action_candidates':len(actions),
             'input_checksums':{p.name:compute_sha256(p) for p in config['dataset_dir'].glob('*.json') if p.name!='manifest.json'},
             'collection':manifest.get('collection'),'ground_truth_review':manifest.get('ground_truth_review'),'tasks':[]}
        if not tasks:
            directory,metadata=run('build',config_path,config)
            raw['ui_run_id']=metadata['run_id'];row['graph_artifacts']=directory.relative_to(ROOT).as_posix()
            row['task_target_presence']=[{'task':s['name'],'entry_present':s['entry_node'] in graph,
                                         'target_present':s['target_node'] in graph,
                                         'registered_for_this_snapshot':False} for _,s in scenarios]
        for task_path,task in tasks:
            entry,target=validate_scenario(task,config['dataset_id'],graph,actions)
            env=AttackPathEnv(graph,actions,entry,target,args.max_steps,task['goal_mode'],
                              goal_spec=resolve_and_validate_goal_spec(task,graph,entry,target))
            task_result={'scenario_id':task['name'],'entry_node':entry,'target_node':target,'goal_spec':env.goal_spec,
                         'initial_actions':env.get_available_actions(env.initial_state()),'models':[]}
            for seed in args.seeds:
                directory,metadata=run('all',config_path,config,task_path,seed)
                expected={**environment_context(env),'dataset_id':config['dataset_id'],'scenario_id':task['name'],
                          'dataset_checksums':row['input_checksums'],'gamma':.9,'reward_profile':'R1','reward_configuration_version':'R1-v1'}
                table=load_q_table_model(directory/'q_table.json',env,expected_metadata=expected)
                original=QLearningAgent(env.clone(),seed=seed);original.train(args.episodes)
                loaded=QLearningAgent(env.clone(),seed=seed);loaded.q_table=table
                equal=table==original.q_table;policy=loaded.evaluate()==original.evaluate()
                assert equal and policy
                assert all(loaded.choose_action(s,env.get_available_actions(s),0)==original.choose_action(s,env.get_available_actions(s),0) for s,a in table)
                task_result['models'].append({'seed':seed,'model':(directory/'q_table.json').relative_to(ROOT).as_posix(),
                    'run_id':metadata['run_id'],'qtable_equal':equal,'policy_equal':policy,'budget_preserved':True,
                    'budgets':sorted({s.remaining_steps for s,a in table}) if env.is_a3 else None,
                    'success':loaded.evaluate()['success'],'path_length':loaded.evaluate()['path_length'],
                    'training_seconds':metadata.get('training_seconds'),'evaluation_seconds':metadata.get('evaluation_seconds'),
                    'action_model_version':env.action_model_version,'state_schema_version':metadata.get('state_schema_version'),
                    'model_context_version':metadata.get('model_context_version'),'initial_qtable_empty':True})
                run('collect-paths',config_path,config,task_path,seed,['--model-file',str(directory/'q_table.json')])
                if seed==args.seeds[0]:raw['ui_run_id']=metadata['run_id']
            directory,metadata=run('analyze',config_path,config,task_path,args.seeds[0],
                                  ['--seeds',*[str(seed) for seed in args.seeds],'--remediation-limit','10'])
            raw['ui_analysis_run_id']=metadata['run_id']
            task_result['analysis']=(directory/'analysis_report.json').relative_to(ROOT).as_posix()
            report=json.loads((directory/'analysis_report.json').read_text())
            assert len(report['remediation'])==len({json.dumps(r['change'],sort_keys=True) for r in report['remediation']})
            task_result['independent_interventions']=report['independent_interventions_simulated']
            row['tasks'].append(task_result)
        config_path.write_text(yaml.safe_dump(raw,sort_keys=False,allow_unicode=True),encoding='utf-8')
        records.append(row);(out/'snapshot_and_model_verification.json').write_text(json.dumps(records,indent=2))
        print(config['dataset_id'],'verified',flush=True)
    if 'baseline' in snapshots and 'restored' in snapshots:
        b,bm,bd,bg,ba=snapshots['baseline'];r,rm,rd,rg,ra=snapshots['restored']
        comparison=compare_snapshots(b['dataset_id'],r['dataset_id'],bd,rd,bg,rg,ba,ra,bm,rm)
        comparison['collection_equivalence']=collection_equivalence(bm,rm)
        comparison['rollback_verified']=None
        comparison['rollback_verification_status']='not_established'
        (out/'baseline_restored_comparison.json').write_text(json.dumps(comparison,indent=2))
    print('Verification artifacts:',out)


if __name__=='__main__':main()
