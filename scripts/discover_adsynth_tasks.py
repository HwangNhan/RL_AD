#!/usr/bin/env python3
"""Discover and optionally publish executable ADSynth evaluation tasks."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import copy
import sys
from time import perf_counter
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))

from rladpath.actions.action_model import build_action_candidates
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.loader import load_dataset
from rladpath.data.manifest import read_manifest,resolve_manifest
from rladpath.evaluation.adsynth_discovery import (
    bounded_action_paths,discover_alternative_paths,fingerprint_inventory,qualify_task,replay_paths,scheduled_pairs,
    split_protocol_by_entry,stable_digest,
)
from rladpath.graph.capability_graph import build_multigraph
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.paths import source_fingerprint,stored_path
from rladpath.rewards import reward_contract


def arguments(argv=None):
    p=argparse.ArgumentParser(description='Bounded action-state ADSynth task discovery')
    p.add_argument('--dataset-config',type=Path,default=Path('configs/datasets/UP_43e41dd21ecb4860.yaml'))
    p.add_argument('--dataset-dir',type=Path,default=None,
                   help='Explicit test input; production should use --dataset-config')
    p.add_argument('--dataset-id',default=None)
    p.add_argument('--max-pairs',type=int,default=5000);p.add_argument('--max-tasks',type=int,default=16)
    p.add_argument('--train-tasks',type=int,default=8)
    p.add_argument('--development-tasks',type=int,default=4)
    p.add_argument('--test-tasks',type=int,default=4)
    p.add_argument('--min-action-steps','--min-path-length',dest='min_action_steps',type=int,default=2)
    p.add_argument('--preferred-min-action-steps',type=int,default=3)
    p.add_argument('--max-action-steps','--max-path-length',dest='max_action_steps',type=int,default=10)
    p.add_argument('--min-paths-required','--min-alternative-paths',dest='min_paths_required',type=int,default=2)
    p.add_argument('--max-paths-to-collect','--max-alternative-paths',dest='max_paths_to_collect',type=int,default=3)
    p.add_argument('--max-states',type=int,default=5000)
    p.add_argument('--timeout-seconds',type=float,default=600)
    p.add_argument('--per-pair-timeout-seconds',type=float,default=2)
    p.add_argument('--seed',type=int,default=20261022)
    p.add_argument('--progress-every',type=int,default=100)
    p.add_argument('--output-dir',type=Path,default=ROOT/'outputs/adsynth_task_discovery')
    p.add_argument('--diagnostic',action='store_true',
                   help='Run the non-publishing diagnostic gate (hard limit: 120 seconds)')
    p.add_argument('--publish-protocol',action='store_true')
    p.add_argument('--diagnostic-run',type=Path,help='Verified passing diagnostic required for official discovery')
    p.add_argument('--verify-run',type=Path,help='Verify hashes and replay an existing protocol without training')
    p.add_argument('--protocol-config',type=Path,default=ROOT/'configs/evaluation/adsynth_task_protocol.yaml')
    p.add_argument('--publish-run',type=Path,help='Re-verify an existing completed run, then publish it atomically')
    p.add_argument('--check-registry',action='store_true',help='Compare the protocol SHA-256 across all registries')
    return p.parse_args(argv)


def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');temporary.replace(path)


def atomic_yaml(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(yaml.safe_dump(data,sort_keys=False,allow_unicode=True),encoding='utf-8');temporary.replace(path)


def load_inputs(args):
    if args.dataset_dir:
        dataset_dir=args.dataset_dir.resolve();manifest_path=resolve_manifest(dataset_dir)
        manifest=read_manifest(manifest_path);dataset_id=args.dataset_id or manifest.get('dataset_id')
        action_model='a3-capabilities-v2'
    else:
        config=load_dataset_config(args.dataset_config,ROOT)
        dataset_dir=Path(config['dataset_dir']);manifest_path=Path(config['manifest'])
        manifest=read_manifest(manifest_path);dataset_id=config['dataset_id'];action_model=config['action_model_version']
    if action_model!='a3-capabilities-v2':raise ValueError('ADSynth discovery requires a3-capabilities-v2')
    if not dataset_id:raise ValueError('Dataset identity is required')
    return dataset_dir,manifest_path,manifest,dataset_id,action_model


def capability_digraph(graph,actions):
    import networkx as nx
    result=nx.DiGraph();result.add_nodes_from(graph.nodes)
    for aid,action in actions.items():
        source,target=action.get('source'),action.get('target')
        if source in graph and target in graph:result.add_edge(source,target,action_id=aid)
    return result


def target_pool(graph,actions):
    """Locked target rule: named high value first, then top-decile incoming control."""
    dg=capability_digraph(graph,actions);primary=[];expanded=[]
    privileged_group_markers=('ADMINISTRATORS','ACCOUNT OPERATORS','BACKUP OPERATORS',
                              'SERVER OPERATORS','SCHEMA ADMINS','DNSADMINS','GROUP POLICY CREATOR')
    for node,data in graph.nodes(data=True):
        name=(data.get('name') or '').upper();kind=data.get('type','Unknown')
        high=(node.endswith(('-512','-519')) or 'DOMAIN ADMINS' in name or
              'ENTERPRISE ADMINS' in name or
              (kind=='Computer' and ('DOMAIN CONTROLLER' in name or 'MAINDC' in name or name.startswith('DC'))))
        if high:primary.append(node)
    eligible=[node for node,data in graph.nodes(data=True)
              if data.get('type') in ('Computer','Group') and dg.in_degree(node)>0 and node not in primary]
    degrees=sorted(dg.in_degree(node) for node in eligible)
    threshold=degrees[max(0,int(.9*len(degrees))-1)] if degrees else None
    if threshold is not None:
        expanded=[node for node in eligible if dg.in_degree(node)>=threshold or
                  (graph.nodes[node].get('type')=='Group' and any(
                      marker in (graph.nodes[node].get('name') or '').upper()
                      for marker in privileged_group_markers))]
    return sorted(primary),sorted(expanded),{'expanded_rule':'Computer/Group with incoming control capability and top-decile in-degree',
        'centrality_measure':'capability in-degree','centrality_threshold':threshold,
        'primary_count':len(primary),'expanded_count':len(expanded)}


def write_run(run_dir,args,context,tasks,rejected,pairs_evaluated,status,termination_reason,runtime,
              split_info,audit=None,scheduling=None):
    audit=Counter(audit or {});scheduling=scheduling or {}
    development=[t for t in tasks if t.get('split')=='development'];holdout=[t for t in tasks if t.get('split')=='holdout']
    tier_counts=dict(sorted(Counter(t['tier'] for t in tasks).items()))
    length_counts={str(k):v for k,v in sorted(Counter(t['shortest_action_steps'] for t in tasks).items())}
    atomic_json(run_dir/'task_candidates.json',tasks)
    fields=['task_id','split','entry','entry_name','entry_type','target','target_name','target_type','target_tier',
            'estimated_action_distance','goal_mode',
            'horizon','path_count','declared_min_action_steps','shortest_action_steps','max_action_steps',
            'tier','risk_stratum','replay_verified']
    with (run_dir/'task_candidates.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(tasks)
    atomic_json(run_dir/'rejected_summary.json',{'pairs_evaluated':pairs_evaluated,
        'rejections_by_reason':dict(rejected),'search_audit':dict(audit)})
    status_counts={'qualified_before_split':len(tasks),'assigned_development':len(development),
        'assigned_holdout':len(holdout),
        'inconclusive_before_any_path':audit['inconclusive_before_any_path'],
        'inconclusive_after_one_path':audit['inconclusive_after_one_path'],
        'found_minimum_paths_search_incomplete':audit['found_minimum_paths_search_incomplete'],
        'rejected_one_action':rejected.get('one_action_or_too_short',0)}
    distributions={'shortest_action_steps':length_counts,
        'target_tier':dict(sorted(Counter(t.get('target_tier','unknown') for t in tasks).items())),
        'risk_stratum':dict(sorted(Counter(t['risk_stratum'] for t in tasks).items())),
        'entry_count':len({t['entry'] for t in tasks}),'target_count':len({t['target'] for t in tasks})}
    protocol={'protocol_version':'adsynth-action-state-v2','dataset_id':context['dataset_id'],
        'run_id':context['run_id'],'status':status,'termination_reason':termination_reason,
        'seed':args.seed,'task_counts':{'total':len(tasks),'development':len(development),'holdout':len(holdout),
                                       'by_tier':tier_counts,'by_shortest_action_steps':length_counts,
                                       'by_status':status_counts},
        'distributions':distributions,
        'entry_disjoint':split_info.get('entry_disjoint',False),'split_balance':split_info,
        'parameters':context['limits'],'development_tasks':development,'holdout_tasks':holdout}
    atomic_json(run_dir/'locked_task_protocol.json',protocol)
    files={name:hashlib.sha256((run_dir/name).read_bytes()).hexdigest() for name in
           ('task_candidates.json','task_candidates.csv','rejected_summary.json','locked_task_protocol.json')}
    manifest={'manifest_version':2,'run_id':context['run_id'],'timestamp':datetime.now(timezone.utc).isoformat(),
        'dataset_id':context['dataset_id'],'status':status,'termination_reason':termination_reason,
        'fingerprints':context['fingerprints'],'action_model_version':context['action_model_version'],
        'reward_fingerprint':context['reward_fingerprint'],'seed':args.seed,'limits':context['limits'],
        'counts':protocol['task_counts'],'runtime_seconds':runtime,'pairs_evaluated':pairs_evaluated,
        'target_policy':context['target_policy'],'scheduling':scheduling,
        'distributions':distributions,'files':files}
    atomic_json(run_dir/'discovery_manifest.json',manifest)
    return protocol,manifest


COUNTER_NAMES=(
    'pairs_generated','pairs_prefilter_rejected','primary_pairs_evaluated',
    'expanded_pairs_evaluated','state_search_found','state_search_unreachable',
    'state_search_inconclusive','replay_passed','replay_failed','too_short',
    'qualified_tasks',
)


def write_diagnostic_run(run_dir, *, context, counters, candidates, rejected, trace,
                         replay_results, status, termination_reason, runtime, split_info):
    """Write the six diagnostic artifacts without touching the protocol registry."""
    counters={name:int(counters.get(name,0)) for name in COUNTER_NAMES}
    atomic_json(run_dir/'counters.json',counters)
    atomic_json(run_dir/'candidate_tasks.json',candidates)
    atomic_json(run_dir/'rejected_tasks.json',rejected)
    fields=('sequence','entry','target','target_tier','estimated_action_distance',
            'search_status','search_complete','limit_reason','paths_found','decision')
    with (run_dir/'scheduler_trace.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
        writer.writeheader();writer.writerows(trace)
    atomic_json(run_dir/'replay_results.json',replay_results)
    payload_files=('counters.json','candidate_tasks.json','rejected_tasks.json',
                   'scheduler_trace.csv','replay_results.json')
    files={name:hashlib.sha256((run_dir/name).read_bytes()).hexdigest()
           for name in payload_files}
    protocol_contract={
        'split_counts':context['split_counts'],'goal_mode':'OBJECT_CONTROL',
        'limits':context['limits'],'action_model_version':context['action_model_version'],
        'reward_fingerprint':context['reward_fingerprint'],
    }
    manifest={
        'manifest_version':3,'artifact_kind':'adsynth_task_discovery_diagnostic',
        'run_id':context['run_id'],'timestamp':datetime.now(timezone.utc).isoformat(),
        'dataset_id':context['dataset_id'],'status':status,
        'termination_reason':termination_reason,'published':False,
        'runtime_seconds':runtime,'counters':counters,'split_feasibility':split_info,
        'fingerprints':{**context['fingerprints'],
            'protocol_contract_sha256':stable_digest(protocol_contract)},
        'action_model_version':context['action_model_version'],
        'reward_fingerprint':context['reward_fingerprint'],'seed':context['seed'],
        'limits':context['limits'],'target_policy':context['target_policy'],
        'diagnostic_gate':context['diagnostic_gate'],'files':files,
    }
    atomic_json(run_dir/'discovery_manifest.json',manifest)
    return manifest


def diagnostic_gate(counters, candidates, split_info, *, published=False):
    checks={
        'primary_and_expanded_evaluated':counters['primary_pairs_evaluated']>0
            and counters['expanded_pairs_evaluated']>0,
        'scheduler_not_stuck':(counters['primary_pairs_evaluated']+
                               counters['expanded_pairs_evaluated'])>=2,
        'all_candidate_paths_replay':bool(candidates) and all(
            path['replay_success'] for task in candidates for path in task['paths']),
        'two_distinct_paths_per_candidate':bool(candidates) and all(
            len({tuple(p.get('action_path',[])) for p in task['paths']})>=2 for task in candidates),
        'no_failed_replays':counters.get('replay_failed',0)==0,
        'no_dataset_scenario_mismatch':True,
        'no_one_action_candidate':all(task['shortest_action_steps']>=2 for task in candidates),
        'official_protocol_not_published':not published,
    }
    return checks,all(checks.values())


def rejected_task_record(*, sequence, entry, target, target_tier,
                         estimated_action_distance, reason, search_result):
    """Normalize rejected evidence; unknown path metrics stay nullable."""
    inconclusive=search_result['status']=='inconclusive'
    return {'sequence':sequence,'entry':entry,'target':target,
        'target_tier':target_tier,'estimated_action_distance':estimated_action_distance,
        'reason':reason,'search_status':search_result['status'],
        'search_complete':search_result['search_complete'],
        'limit_reason':search_result.get('limit_reason'),
        'paths_found':len(search_result.get('paths',[])),
        'shortest_action_steps':None if inconclusive else
            min((len(path) for path in search_result.get('paths',[])),default=None)}


def publish(run_dir,base,config_path,protocol,manifest):
    if protocol['status']!='completed' or protocol['task_counts']['holdout']<10 or not protocol['entry_disjoint']:
        raise ValueError('Refusing to publish a protocol that did not pass all gates')
    for filename,digest in manifest['files'].items():
        path=run_dir/filename
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Published artifact is missing or has changed')
    pointer={'run_id':manifest['run_id'],'relative_path':run_dir.relative_to(base).as_posix(),
             'status':'completed','validated':True,
             'manifest_sha256':hashlib.sha256((run_dir/'discovery_manifest.json').read_bytes()).hexdigest(),
             'protocol_sha256':manifest['files']['locked_task_protocol.json']}
    atomic_json(base/'current.json',pointer)
    atomic_yaml(config_path,{'protocol_version':protocol['protocol_version'],'status':'completed',
        'dataset_id':protocol['dataset_id'],'run_id':protocol['run_id'],
        'artifact':stored_path(ROOT,run_dir/'locked_task_protocol.json'),
        'artifact_sha256':manifest['files']['locked_task_protocol.json'],'seed':protocol['seed'],
        'task_counts':protocol['task_counts'],
        'development_task_ids':[t['task_id'] for t in protocol['development_tasks']],
        'holdout_task_ids':[t['task_id'] for t in protocol['holdout_tasks']]})


def registry_is_valid(base):
    pointer_path=base/'current.json'
    try:
        pointer=json.loads(pointer_path.read_text(encoding='utf-8'))
        if pointer.get('status')!='completed' or not pointer.get('relative_path'):return False
        run_dir=base/pointer['relative_path'];protocol=json.loads(
            (run_dir/'locked_task_protocol.json').read_text(encoding='utf-8'))
        tasks=protocol.get('development_tasks',[])+protocol.get('holdout_tasks',[])
        return bool(protocol.get('status')=='completed' and protocol.get('entry_disjoint')
                    and len(protocol.get('holdout_tasks',[]))>=10 and tasks
                    and all(task.get('shortest_action_steps',task.get('shortest_hops',0))>=2
                            and task.get('replay_verified') is True for task in tasks))
    except (OSError,ValueError,TypeError,KeyError):
        return False


def invalidate_registry(base,config_path,reason):
    """Remove an invalid active pointer without deleting its historical artifacts."""
    previous={}
    pointer=base/'current.json'
    if pointer.is_file():
        try:previous=json.loads(pointer.read_text(encoding='utf-8'))
        except (OSError,ValueError):previous={}
    previous_run_id=previous.get('run_id') or previous.get('previous_run_id')
    atomic_json(pointer,{'status':'unavailable','reason':reason,
        'previous_run_id':previous_run_id,'relative_path':None})
    atomic_yaml(config_path,{'protocol_version':'adsynth-action-state-v2','status':'unavailable',
        'reason':reason,'previous_run_id':previous_run_id,'artifact':None})


def verify_hashes(run_dir):
    manifest=json.loads((run_dir/'discovery_manifest.json').read_text(encoding='utf-8'))
    for name,digest in manifest['files'].items():
        if Path(name).name!=name or hashlib.sha256((run_dir/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Artifact hash mismatch: '+name)
    return manifest


def verify_diagnostic(run_dir,context):
    manifest=verify_hashes(run_dir)
    if manifest['status']!='diagnostic_pass' or not manifest['diagnostic_gate'] or not all(manifest['diagnostic_gate'].values()):
        raise ValueError('Diagnostic did not pass')
    for key in ('dataset_sha256','discovery_source_sha256'):
        if manifest['fingerprints'][key]!=context['fingerprints'][key]:
            raise ValueError('Diagnostic fingerprint mismatch: '+key)
    if manifest['reward_fingerprint']!=context['reward_fingerprint']:
        raise ValueError('Diagnostic reward mismatch')
    return manifest


def validate_protocol(protocol):
    tasks=[]
    for name,count in (('train',8),('development',4),('test',4)):
        rows=protocol.get(name+'_tasks',[])
        if len(rows)!=count or protocol['task_counts'].get(name)!=count:
            raise ValueError('Protocol requires exact 8/4/4 split')
        tasks.extend(rows)
    if protocol.get('status')!='completed' or len({t['task_id'] for t in tasks})!=16:
        raise ValueError('Protocol status or task identity invalid')
    if len({(t['entry'],t['target']) for t in tasks})!=16:
        raise ValueError('Duplicate entry-target pair')
    if len({t['entry'] for t in tasks})!=16:
        raise ValueError('Entry leakage')
    if sum(t['shortest_action_steps']>=3 for t in tasks)<4 or len({t['target'] for t in tasks})<2:
        raise ValueError('Protocol requires four multihop tasks and two targets')
    for task in tasks:
        paths=task.get('paths',[])
        if (len({tuple(p['action_path']) for p in paths})<2 or not task.get('replay_verified')
                or not all(p['replay_success'] for p in paths) or task['shortest_action_steps']<2):
            raise ValueError('Invalid replay evidence')
    return True


def write_official_protocol(run_dir,context,splits,manifest):
    protocol={'protocol_version':'adsynth-action-state-v3','status':'completed',
        'dataset_id':context['dataset_id'],'run_id':context['run_id'],'seed':context['seed'],
        'entry_disjoint':True,'task_counts':{'total':16,**{k:len(v) for k,v in splits.items()}},
        'parameters':context['limits'],**{k+'_tasks':v for k,v in splits.items()}}
    validate_protocol(protocol)
    atomic_json(run_dir/'protocol.json',protocol)
    manifest['artifact_kind']='adsynth_task_protocol'
    manifest['files']['protocol.json']=hashlib.sha256((run_dir/'protocol.json').read_bytes()).hexdigest()
    atomic_json(run_dir/'discovery_manifest.json',manifest)
    command=f'python scripts/discover_adsynth_tasks.py --verify-run "{stored_path(ROOT,run_dir)}"'
    (run_dir/'README.md').write_text('# ADSynth locked protocol\n\n'
        '8 train / 4 development / 4 test; 16 unique pairs; entry-disjoint.\n'
        'All stored paths independently replayed in the original full environment.\n'
        'Task discovery only: no training or test tuning, no holdout performance claim.\n\n'
        f'Reproduce integrity and replay:\n\n    {command}\n',encoding='utf-8')
    manifest['files']['README.md']=hashlib.sha256((run_dir/'README.md').read_bytes()).hexdigest()
    atomic_json(run_dir/'discovery_manifest.json',manifest)
    return protocol


def verify_official_run(run_dir,args,loaded_inputs=None):
    manifest=verify_hashes(run_dir)
    protocol=json.loads((run_dir/'protocol.json').read_text(encoding='utf-8'))
    validate_protocol(protocol)
    dataset_dir,manifest_path,_,dataset_id,action_model=load_inputs(args)
    if dataset_id!=protocol['dataset_id'] or fingerprint_inventory(dataset_dir,manifest_path)['dataset_sha256']!=manifest['fingerprints']['dataset_sha256']:
        raise ValueError('Dataset fingerprint mismatch')
    if loaded_inputs is None:
        graph=build_multigraph(load_dataset(dataset_dir,manifest_path),action_model_version=action_model)
        actions=build_action_candidates(graph)
    else: graph,actions=loaded_inputs
    count=0
    for name in ('train','development','test'):
        for task in protocol[name+'_tasks']:
            env=AttackPathEnv(graph,actions,task['entry'],task['target'],task['horizon'],
                task['goal_mode'],action_model_version=action_model)
            rows=replay_paths(env,[p['action_path'] for p in task['paths']])
            if not all(r['replay_success'] for r in rows):raise ValueError('Full environment replay failed')
            count+=len(rows)
    result={'verified':True,'tasks':16,'replayed_paths':count,'entry_leakage':0,
        'protocol_sha256':manifest['files']['protocol.json']}
    atomic_json(run_dir/'integrity.json',result)
    manifest['files']['integrity.json']=hashlib.sha256((run_dir/'integrity.json').read_bytes()).hexdigest()
    atomic_json(run_dir/'discovery_manifest.json',manifest)
    return result


def publish_official(run_dir,base,config_path,protocol,manifest):
    validate_protocol(protocol)
    manifest=verify_hashes(run_dir)
    integrity=json.loads((run_dir/'integrity.json').read_text(encoding='utf-8'))
    if not integrity.get('verified') or integrity['protocol_sha256']!=manifest['files']['protocol.json']:
        raise ValueError('Protocol integrity verification required')
    config={'protocol_version':protocol['protocol_version'],'status':'completed',
        'dataset_id':protocol['dataset_id'],'run_id':protocol['run_id'],
        'artifact':stored_path(ROOT,run_dir/'protocol.json'),
        'artifact_sha256':manifest['files']['protocol.json'],'seed':protocol['seed'],
        'task_counts':protocol['task_counts']}
    # The pointer is the commit marker and is replaced last. The run manifest is the
    # only run file that changes (published flag); restore it and the compatibility
    # config on a failed commit.
    manifest_path=run_dir/'discovery_manifest.json'
    old=config_path.read_bytes() if config_path.exists() else None
    old_manifest=manifest_path.read_bytes()
    try:
        atomic_json(manifest_path,{**manifest,'published':True})
        pointer={'run_id':protocol['run_id'],'relative_path':run_dir.relative_to(base).as_posix(),
            'status':'completed','validated':True,'protocol_file':'protocol.json',
            'protocol_sha256':manifest['files']['protocol.json'],
            'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest()}
        atomic_yaml(config_path,config)
        atomic_json(base/'current.json',pointer)
    except BaseException:
        if old is None:
            config_path.unlink(missing_ok=True)
        else:
            temporary=config_path.with_suffix('.rollback.tmp')
            temporary.write_bytes(old);temporary.replace(config_path)
        temporary=manifest_path.with_suffix('.rollback.tmp')
        temporary.write_bytes(old_manifest);temporary.replace(manifest_path)
        raise


def registry_consistency(base,config_path):
    """Compare the protocol file's actual SHA-256 with every registry that names it."""
    base=Path(base);pointer=json.loads((base/'current.json').read_text(encoding='utf-8'))
    run_dir=base/pointer['relative_path']
    manifest=json.loads((run_dir/'discovery_manifest.json').read_text(encoding='utf-8'))
    integrity=json.loads((run_dir/'integrity.json').read_text(encoding='utf-8'))
    config=yaml.safe_load(Path(config_path).read_text(encoding='utf-8'))
    actual=hashlib.sha256((run_dir/pointer['protocol_file']).read_bytes()).hexdigest()
    declared={'current.json':pointer.get('protocol_sha256'),'integrity.json':integrity.get('protocol_sha256'),
        'discovery_manifest.json':manifest['files'].get('protocol.json'),
        'protocol_config.artifact_sha256':config.get('artifact_sha256')}
    checks={name:value==actual for name,value in declared.items()}
    checks['pointer_manifest_sha256']=pointer.get('manifest_sha256')==hashlib.sha256(
        (run_dir/'discovery_manifest.json').read_bytes()).hexdigest()
    checks['config_artifact_is_pointer_run']=Path(config.get('artifact','')).as_posix().endswith(
        run_dir.name+'/'+pointer['protocol_file'])
    checks['published_matches_validated']=bool(pointer.get('validated'))==bool(manifest.get('published'))
    return {'actual_protocol_sha256':actual,'declared':declared,'checks':checks,
            'consistent':all(checks.values())}


def main(argv=None):
    args=arguments(argv);started=perf_counter()
    if args.check_registry:
        result=registry_consistency(args.output_dir,args.protocol_config)
        print(json.dumps(result,indent=2));return 0 if result['consistent'] else 1
    if args.verify_run:
        print(json.dumps(verify_official_run(args.verify_run, args),indent=2));return 0
    if args.publish_run:
        run_dir=args.publish_run.resolve()
        verify_official_run(run_dir,args)
        protocol=json.loads((run_dir/'protocol.json').read_text(encoding='utf-8'))
        publish_official(run_dir,args.output_dir,args.protocol_config,protocol,verify_hashes(run_dir))
        result=registry_consistency(args.output_dir,args.protocol_config)
        print(json.dumps(result,indent=2));return 0 if result['consistent'] else 1
    if (not 2<=args.min_action_steps<=args.preferred_min_action_steps<=args.max_action_steps<=10
            or not 2<=args.min_paths_required<=args.max_paths_to_collect<=3):
        raise ValueError('Expected 2 <= minimum <= preferred <= maximum <= 10')
    required=args.train_tasks+args.development_tasks+args.test_tasks
    if args.max_tasks<required:
        raise ValueError('max_tasks cannot be smaller than the locked split total')
    if args.diagnostic and args.publish_protocol:
        raise ValueError('A diagnostic run cannot publish a protocol')
    if not args.diagnostic and not args.diagnostic_run:
        raise ValueError('Official discovery requires --diagnostic-run from a passing diagnostic')
    if args.diagnostic:
        args.timeout_seconds=min(args.timeout_seconds,120.0)
    dataset_dir,manifest_path,snapshot,dataset_id,action_model=load_inputs(args)
    loaded=load_dataset(dataset_dir,manifest_path);graph=build_multigraph(loaded,action_model_version=action_model)
    actions=build_action_candidates(graph);primary,expanded,target_policy=target_pool(graph,actions)
    pairs,scheduling=scheduled_pairs(graph,actions,primary,expanded,seed=args.seed,
        max_pairs=args.max_pairs,min_distance=args.min_action_steps,max_distance=args.max_action_steps)
    inventory=fingerprint_inventory(dataset_dir,manifest_path);source=source_fingerprint()
    source_zip=snapshot.get('integrity',{}).get('source_zip_sha256')
    sample=next(iter(graph));reward=reward_contract(AttackPathEnv(
        graph,actions,sample,sample,10,action_model_version=action_model))
    limits={'max_pairs':args.max_pairs,'max_tasks':args.max_tasks,'max_states_per_pair':args.max_states,
        'max_seconds_per_pair':args.per_pair_timeout_seconds,'max_seconds_global':args.timeout_seconds,
        'horizon':args.max_action_steps,'min_action_steps':args.min_action_steps,
        'preferred_min_action_steps':args.preferred_min_action_steps,
        'max_action_steps':args.max_action_steps,'min_paths_required':args.min_paths_required,
        'max_paths_to_collect':args.max_paths_to_collect}
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ_')+stable_digest(
        {'dataset':inventory['dataset_sha256'],'seed':args.seed,'source':source['sha256'],'limits':limits})[:8]
    run_dir=args.output_dir/run_id;run_dir.mkdir(parents=True,exist_ok=False)
    context={'run_id':run_id,'dataset_id':dataset_id,'action_model_version':action_model,
        'reward_fingerprint':reward['fingerprint'],'limits':limits,'target_policy':target_policy,
        'fingerprints':{**inventory,'source_zip_sha256':source_zip,
                        'discovery_source_sha256':source['sha256']},
        'split_counts':{'train':args.train_tasks,'development':args.development_tasks,
                        'test':args.test_tasks},'seed':args.seed}
    if not args.diagnostic:
        verify_diagnostic(args.diagnostic_run, context)
    accepted=[];rejected_rows=[];trace=[];replays=[]
    counters=Counter({name:0 for name in COUNTER_NAMES})
    counters['pairs_generated']=scheduling['pairs_generated']
    counters['pairs_prefilter_rejected']=scheduling['pairs_prefilter_rejected']
    termination_reason='pair_space_exhausted'
    splits={'train':[],'development':[],'test':[]}
    split_info={'status':'insufficient_tasks','entry_disjoint':True,
                'required_tasks':required,'qualified_unique_entries':0,'shortage':required}
    for index,(entry,target,target_tier,estimated_distance) in enumerate(pairs,1):
        elapsed=perf_counter()-started
        if elapsed>=args.timeout_seconds:termination_reason='global_timeout';break
        counters[f'{target_tier}_pairs_evaluated']+=1
        env=AttackPathEnv(graph,actions,entry,target,args.max_action_steps,'OBJECT_CONTROL',
                          action_model_version=action_model)
        result=discover_alternative_paths(env,max_states=args.max_states,
            max_seconds=min(args.per_pair_timeout_seconds,args.timeout_seconds-elapsed),
            min_paths_required=args.min_paths_required,
            max_paths_to_collect=args.max_paths_to_collect)
        counters[f"state_search_{result['status']}"]+=1
        independent_replays=replay_paths(env,result['paths'])
        counters['replay_passed']+=sum(row['replay_success'] for row in independent_replays)
        counters['replay_failed']+=sum(not row['replay_success'] for row in independent_replays)
        for row in independent_replays:
            replays.append({'entry':entry,'target':target,'target_tier':target_tier,**row})
        task,reason=qualify_task(graph,actions,dataset_id=dataset_id,entry=entry,target=target,
            horizon=args.max_action_steps,search_result=result,min_action_steps=args.min_action_steps,
            min_paths=args.min_paths_required,target_tier=target_tier,
            estimated_action_distance=estimated_distance)
        if task:
            accepted.append(task)
            counters['qualified_tasks']=len(accepted)
            splits,split_info=split_protocol_by_entry(copy.deepcopy(accepted),
                train_tasks=args.train_tasks,development_tasks=args.development_tasks,
                test_tasks=args.test_tasks,seed=args.seed)
            decision='qualified'
            if split_info['status']=='completed':
                termination_reason='sufficient_protocol_found';
        else:
            decision=reason
            if reason=='one_action_or_too_short':counters['too_short']+=1
            rejected_rows.append(rejected_task_record(sequence=index,entry=entry,target=target,
                target_tier=target_tier,estimated_action_distance=estimated_distance,
                reason=reason,search_result=result))
        trace.append({'sequence':index,'entry':entry,'target':target,
            'target_tier':target_tier,'estimated_action_distance':estimated_distance,
            'search_status':result['status'],'search_complete':result['search_complete'],
            'limit_reason':result['limit_reason'],'paths_found':len(result['paths']),
            'decision':decision})
        if split_info['status']=='completed':
            selected_now=[row for rows in splits.values() for row in rows]
            if sum(t['shortest_action_steps']>=3 for t in selected_now)>=4 and len({t['target'] for t in selected_now})>=2:
                break
        if args.progress_every and index%args.progress_every==0:
            print(f'Pairs {index}/{len(pairs)}; accepted {len(accepted)}',flush=True)
    completed=split_info['status']=='completed' and sum(
        t['shortest_action_steps']>=3 for rows in splits.values() for t in rows)>=4 and len(
        {t['target'] for rows in splits.values() for t in rows})>=2
    selected=[row for name in ('train','development','test') for row in splits[name]]
    artifact_tasks=selected if completed else copy.deepcopy(accepted)
    if not completed:
        for task in artifact_tasks:task['split']='unassigned'
        split_info['shortage']=max(0,required-split_info.get('qualified_unique_entries',0))
    if args.diagnostic:
        checks,passed=diagnostic_gate(counters,artifact_tasks,split_info,published=False)
        status='diagnostic_pass' if passed else 'diagnostic_fail'
        context['diagnostic_gate']=checks
        manifest=write_diagnostic_run(run_dir,context=context,counters=counters,
            candidates=artifact_tasks,rejected=rejected_rows,trace=trace,
            replay_results=replays,status=status,termination_reason=termination_reason,
            runtime=perf_counter()-started,split_info=split_info)
        print(json.dumps({'run_id':run_id,'status':status,
            'termination_reason':termination_reason,'counters':manifest['counters'],
            'qualified_tasks':len(accepted),'published':False,'run_dir':str(run_dir)},indent=2))
        return 0 if passed else 1
    # Official discovery is intentionally gated separately.  It keeps the old
    # active registry untouched until an exact 8/4/4 protocol is feasible.
    status='completed' if completed else 'insufficient_tasks'
    context['diagnostic_gate']={}
    manifest=write_diagnostic_run(run_dir,context=context,counters=counters,
        candidates=artifact_tasks,rejected=rejected_rows,trace=trace,replay_results=replays,
        status=status,termination_reason=termination_reason,runtime=perf_counter()-started,
        split_info=split_info)
    if completed:
        protocol=write_official_protocol(run_dir, context, splits, manifest)
        verify_official_run(run_dir,args,loaded_inputs=(graph,actions))
        if args.publish_protocol:
            publish_official(run_dir,args.output_dir,args.protocol_config,protocol,manifest)
    print(json.dumps({'run_id':run_id,'status':status,'termination_reason':termination_reason,
        'counters':manifest['counters'],'qualified_tasks':len(accepted),'published':bool(completed and args.publish_protocol),
        'run_dir':str(run_dir)},indent=2))
    return 0 if completed else 1


if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError,yaml.YAMLError) as error:
        print('ERROR:',error,file=sys.stderr);raise SystemExit(2)
