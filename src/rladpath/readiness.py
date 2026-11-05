"""Read-only gates for replacing provisional lab extracts with reviewed inputs."""
from pathlib import Path
import yaml
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest,compute_sha256
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.scenarios import validate_returned_path
from rladpath.data.dataset_config import load_dataset_config
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import plan,survey
from rladpath.risk import RiskProfile,TAXONOMY


def load_snapshot(config_path,root):
    root=Path(root);config=load_dataset_config(config_path,root)
    manifest=read_manifest(root/config['manifest'])
    if Path(config['manifest']).suffix.lower() in ('.yaml','.yml'):
        if manifest.get('dataset_id')!=config['dataset_id'] or manifest.get('stage')!=config['stage']:raise ValueError('Dataset/manifest identity mismatch')
    data=load_dataset(root/config['dataset_dir'],root/config['manifest'])
    graph=build_multigraph(data,action_model_version=config['action_model_version']);return config,manifest,data,graph,build_action_candidates(graph)


def risk_readiness(actions,dataset_id,config=None):
    rows=[]
    for aid,action in sorted(actions.items()):
        row={**((config or {}).get('by_type',{}).get(action['type'],{}) or {}),**((config or {}).get('by_action',{}).get(aid,{}) or {})}
        rows.append({'action_id':aid,'action_type':action['type'],'source':action['source'],'target':action['target'],
                     **{k:row.get(k) for k in ['success_probability','detection_probability','effort']},
                     'parameter_source':row.get('parameter_source',(config or {}).get('parameter_source')),
                     'taxonomy':TAXONOMY.get(action['type'],{'technique_id':None,'status':'requires_context_review'})})
    try:
        profile=RiskProfile(config,actions,dataset_id)
        return {'ready':True,'profile_id':profile.config['profile_id'],'status':profile.config['status'],'matrix':rows,'profile_sha256':profile.fingerprint}
    except ValueError as exc:return {'ready':False,'status':(config or {}).get('status','missing'),'reason':str(exc),'matrix':rows}


def preflight(config_path,scenario_paths,root,risk_config=None,max_states=2000,max_seconds=2,max_steps=100):
    root=Path(root);config,manifest,data,graph,actions=load_snapshot(config_path,root);scenarios=[]
    for path in scenario_paths:
        record={'path':str(path)};scenarios.append(record)
        try:
            scenario=yaml.safe_load((root/path).read_text(encoding='utf-8-sig'))
            if not isinstance(scenario,dict):raise ValueError('Scenario must be a mapping')
            source,target=validate_scenario(scenario,config['dataset_id'],graph,actions)
            goal_spec=resolve_and_validate_goal_spec(scenario,graph,source,target)
            env=AttackPathEnv(graph,actions,source,target,max_steps,scenario.get('goal_mode','OBJECT_CONTROL'),
                              goal_spec=goal_spec,action_model_version=config.get('action_model_version'))
            search=plan(env,max_states=max_states,max_seconds=max_seconds)
            record.update(configuration_valid=True,scenario_id=scenario['name'],source_id=source,target_id=target,
                          goal_mode=env.goal_mode,goal_spec=env.goal_spec,dijkstra=search,expected_reachable=scenario['expected_reachable'],
                          horizon=max_steps,survey=survey(env,max_states,max_seconds,25))
            if search['reachable'] is None:
                record.update(status='inconclusive',expectation_met=None)
            elif search['reachable'] != scenario['expected_reachable']:
                record.update(status='expectation_mismatch',expectation_met=False)
            else:
                try:
                    if search['reachable']:validate_returned_path(scenario,env,search['path'])
                    record.update(status='expectation_met',expectation_met=True)
                except ValueError as exc:record.update(status='expectation_mismatch',expectation_met=False,error=str(exc))
        except (ValueError,OSError,yaml.YAMLError) as exc:record.update(status='invalid',configuration_valid=False,expectation_met=False,error=str(exc))
    maturity=config.get('collection_status','synthetic_fixture' if config['stage']=='ToyGraph' else 'provisional_lab_extract')
    risk=risk_readiness(actions,config['dataset_id'],risk_config)
    choices=any(r.get('expectation_met') is True and r.get('dijkstra',{}).get('reachable') is True and r.get('survey',{}).get('unique_paths_found',0)>=2 for r in scenarios)
    reviewed=maturity in ('synthetic_fixture','reviewed_final')
    valid=bool(scenarios and all(r.get('configuration_valid') for r in scenarios))
    r1_ready=bool(valid and all(r.get('expectation_met') is True for r in scenarios))
    ready=bool(reviewed and risk['ready'] and choices and r1_ready)
    return {'schema_version':2,'dataset_id':config['dataset_id'],'data_maturity':maturity,
            'gates':{'data_valid':True,'scenario_valid':valid,'r1_ready':r1_ready,'risk_experiment_ready':ready},
            'action_model_version':config['action_model_version'],
            'status':'ready_for_scoped_experiments' if ready else 'integration_only_or_missing_evidence',
            'research_ready':ready,'schema_and_checksums_valid':True,'raw_objects':sum(data.validated_counts.values()),
            'nodes':len(graph),'edges':graph.number_of_edges(),'actions':len(actions),'scenarios':scenarios,
            'risk':risk,'has_reachable_choice':bool(choices),'collection':manifest.get('collection'),
            'supported_action_types':sorted({a['type'] for a in actions.values()}),
            'gpo_abuse_status':'GPO objects may be imported; GPO abuse transition not implemented without application/filtering evidence',
            'dataset_checksums':{p.name:compute_sha256(p) for p in sorted((root/config['dataset_dir']).glob('*.json')) if p.name!='manifest.json'},
            'limitations':['Readiness is scoped to the declared model and supplied scenarios, not exploit validation',
                           'No automatic assertion about enterprise representativeness or the undefined >8000 scale requirement']}


def pending_profile(dataset_id,actions):
    return {'schema_version':1,'profile_id':dataset_id.lower()+'-risk-pending','status':'placeholder_unreviewed',
            'allowed_dataset_ids':[dataset_id],'parameter_source':'pending sourced evidence and review',
            'assumption':'independent_stationary_actions','review':{'reviewer':None,'reviewed_at':None,'evidence':None},
            'weights':{k:None for k in ['effort','detection','goal_value','failure_penalty']},
            'by_type':{kind:{'success_probability':None,'detection_probability':None,'effort':None} for kind in sorted({a['type'] for a in actions.values()})},'by_action':{}}
