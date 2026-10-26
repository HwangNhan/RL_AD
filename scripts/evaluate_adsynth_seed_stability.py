"""Locked paired-seed evaluation of type-balanced Q-learning with/without replay."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter
import uuid
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO_ROOT/'src'))
sys.path.insert(0,str(REPO_ROOT))

from rladpath.actions.action_model import build_action_candidates
from rladpath.agents.qlearning import QLearningAgent
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import compute_sha256
from rladpath.data.validator import validate_dataset_schema
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.graph.capability_graph import build_multigraph
from rladpath.paths import source_fingerprint
from rladpath.pipeline import save_q_table_model,load_q_table_model
from rladpath.planning import replay
from rladpath.scenarios import validate_scenario,resolve_and_validate_goal_spec
from scripts.benchmark_adsynth_official import checkpoint_context


def sha_json(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def portable(path):
    path=Path(path).resolve()
    try:return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:return str(path)


def load_locked(path):
    config=yaml.safe_load(Path(path).read_text(encoding='utf-8-sig'))
    required={'schema_version','evaluation_id','status','dataset_config','scenario_file',
              'action_model_version','seeds','seed_selection','episodes','horizon','alpha','gamma',
              'epsilon_start','epsilon_min','epsilon_decay','exploration_strategy','decay_mode',
              'configurations','claims'}
    if not isinstance(config,dict) or set(config)!=required:
        raise ValueError('Evaluation config fields mismatch')
    if config['schema_version']!=1 or config['status']!='locked_before_run':
        raise ValueError('Evaluation protocol must be schema 1 and locked before run')
    seeds=config['seeds']
    if len(seeds)!=20 or len(set(seeds))!=20 or any(type(v) is not int for v in seeds):
        raise ValueError('Exactly 20 unique integer seeds are required')
    if config['action_model_version']!='a3-capabilities-v2' or config['exploration_strategy']!='type_balanced':
        raise ValueError('Locked evaluation requires A3 and type_balanced exploration')
    if config['configurations']!={'A':{'reverse_episode_replay':False,'reverse_replay_passes':0},
                                  'B':{'reverse_episode_replay':True,'reverse_replay_passes':1}}:
        raise ValueError('Locked evaluation supports only A/B replay-off/replay-on')
    return config


def run_one(base_env,config,context,seed,label,checkpoint_path):
    reverse=config['configurations'][label]['reverse_episode_replay']
    env=base_env.clone()
    agent=QLearningAgent(env,alpha=config['alpha'],gamma=config['gamma'],
        ep_start=config['epsilon_start'],ep_min=config['epsilon_min'],
        ep_decay=config['epsilon_decay'],seed=seed,
        exploration_strategy='type_balanced',decay_mode=config['decay_mode'],
        reverse_episode_replay=reverse)
    if agent.q_table:
        raise ValueError('Evaluation must start from an empty Q-table')
    started=perf_counter();history=agent.train(config['episodes']);training_seconds=perf_counter()-started
    metadata={**context,'seed':seed,'episodes':config['episodes'],'alpha':config['alpha'],
        'epsilon_start':config['epsilon_start'],'epsilon_min':config['epsilon_min'],
        'epsilon_decay':config['epsilon_decay'],'exploration_strategy':'type_balanced',
        'decay_mode':config['decay_mode'],**agent.training_update_metadata(),
        'checkpoint_purpose':'inference_only_policy','evaluation_configuration':label}
    save_q_table_model(checkpoint_path,agent.q_table,metadata)
    loaded=QLearningAgent(base_env.clone(),alpha=config['alpha'],gamma=config['gamma'],
        ep_start=config['epsilon_start'],ep_min=config['epsilon_min'],
        ep_decay=config['epsilon_decay'],seed=seed,exploration_strategy='type_balanced',
        decay_mode=config['decay_mode'],reverse_episode_replay=reverse)
    loaded.q_table=load_q_table_model(checkpoint_path,loaded.env,expected_metadata=metadata)
    if loaded.q_table!=agent.q_table:
        raise ValueError('Checkpoint Q-table round-trip mismatch')
    before=dict(loaded.q_table);started=perf_counter();evaluation=loaded.evaluate(config['horizon']);evaluation_seconds=perf_counter()-started
    if loaded.q_table!=before:
        raise ValueError('Greedy evaluation mutated Q-table')
    action_ids=[row['action_id'] for row in evaluation['actions']]
    replay_result=replay(loaded.env,action_ids)
    if replay_result['success']!=evaluation['success']:
        raise ValueError('Evaluation/replay success mismatch')
    successful_path_length=evaluation['path_length'] if evaluation['success'] else None
    return {'configuration':label,'seed':seed,'reverse_episode_replay':reverse,
        'first_success_episode':agent.first_success_episode,
        'training_success_count':sum(row['success'] for row in history),
        'training_success_rate':sum(row['success'] for row in history)/config['episodes'],
        'greedy_success':evaluation['success'],'replay_success':replay_result['success'],
        'successful_path_length':successful_path_length,
        'evaluation_attempted_steps':evaluation['path_length'],
        'evaluation_termination_reason':evaluation['termination_reason'],
        'evaluation_total_reward':evaluation['total_reward'],
        'evaluation_actions':action_ids,'evaluation_action_details':evaluation['actions'],
        'replay':replay_result,'environment_steps':agent.environment_steps,
        'online_q_updates':agent.online_q_updates,'replay_q_updates':agent.replay_q_updates,
        'total_q_updates':agent.online_q_updates+agent.replay_q_updates,
        'training_seconds':training_seconds,'evaluation_seconds':evaluation_seconds,
        'training_observer_enabled':False,'checkpoint_roundtrip_verified':True,
        'evaluation_q_unchanged':True,'checkpoint':portable(checkpoint_path),
        'training_history':history}


def paired_summary(results,seeds):
    by={(row['configuration'],row['seed']):row for row in results}
    pairs=[];categories=Counter()
    for seed in seeds:
        a,b=by[('A',seed)],by[('B',seed)]
        category=('both_success' if a['greedy_success'] and b['greedy_success'] else
                  'only_A_success' if a['greedy_success'] else
                  'only_B_success' if b['greedy_success'] else 'both_failed')
        categories[category]+=1
        pairs.append({'seed':seed,'category':category,'A':a,'B':b})
    return {'policy_goal_count':{label:sum(by[(label,s)]['greedy_success'] for s in seeds)
                                 for label in ('A','B')},
            'paired_counts':{key:categories[key] for key in
                ('only_A_success','only_B_success','both_success','both_failed')},'pairs':pairs}


def main(argv=None):
    parser=argparse.ArgumentParser(description='Locked 20-seed ADSynth A/B stability evaluation')
    parser.add_argument('--evaluation-config',default='configs/evaluation/adsynth_seed_stability_a1_9.yaml')
    parser.add_argument('--output-dir',default='outputs/a3_seed_stability_20261020')
    args=parser.parse_args(argv)
    locked_path=Path(args.evaluation_config)
    if not locked_path.is_absolute():locked_path=REPO_ROOT/locked_path
    config=load_locked(locked_path)
    dataset_config_path=REPO_ROOT/config['dataset_config'];scenario_path=REPO_ROOT/config['scenario_file']
    dataset_config=yaml.safe_load(dataset_config_path.read_text(encoding='utf-8-sig'))
    dataset_dir=REPO_ROOT/dataset_config['dataset_dir'];manifest_path=REPO_ROOT/dataset_config['manifest']
    data=load_dataset(dataset_dir,manifest_path);validate_dataset_schema(data)
    graph=build_multigraph(data,action_model_version=config['action_model_version'])
    actions=build_action_candidates(graph)
    scenario=yaml.safe_load(scenario_path.read_text(encoding='utf-8-sig'))
    entry,target=validate_scenario(scenario,dataset_config['dataset_id'],graph,actions)
    goal=resolve_and_validate_goal_spec(scenario,graph,entry,target)
    env=AttackPathEnv(graph,actions,entry,target,config['horizon'],scenario.get('goal_mode','OBJECT_CONTROL'),
                      goal,config['action_model_version'])
    dataset_checksums={p.name:compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name!='manifest.json'}
    fingerprint=source_fingerprint()
    context=checkpoint_context(env,dataset_config['dataset_id'],scenario.get('name','adsynth_multihop_dc'),
                               dataset_checksums,config['gamma'])
    context['implementation_fingerprint']=fingerprint
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
    output_root=Path(args.output_dir);output_root=output_root if output_root.is_absolute() else REPO_ROOT/output_root
    run_dir=output_root/run_id;checkpoints=run_dir/'checkpoints';runs_dir=run_dir/'runs'
    checkpoints.mkdir(parents=True,exist_ok=False);runs_dir.mkdir()
    reproduce=['python','scripts/evaluate_adsynth_seed_stability.py','--evaluation-config',portable(locked_path),
               '--output-dir',portable(output_root)]
    protocol={'schema_version':1,'status':'locked_before_training','run_id':run_id,
        'locked_config':config,'locked_config_sha256':compute_sha256(locked_path),
        'dataset_id':dataset_config['dataset_id'],'dataset_checksums':dataset_checksums,
        'dataset_config_sha256':compute_sha256(dataset_config_path),'scenario_sha256':compute_sha256(scenario_path),
        'graph_sha256':sha_json({'nodes':sorted(graph.nodes(data=True)),'edges':sorted(graph.edges(keys=True,data=True))}),
        'action_catalog_sha256':sha_json(actions),'action_count':len(actions),
        'source_fingerprint':fingerprint,'created_utc':datetime.now(timezone.utc).isoformat(),
        'reproduce_argv':reproduce,'claim_scope':config['claims']}
    (run_dir/'protocol_locked.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    results=[]
    for seed in config['seeds']:
        for label in ('A','B'):
            print(f'{label} seed {seed}',flush=True)
            row=run_one(env,config,context,seed,label,checkpoints/f'{label}_seed_{seed}.json')
            results.append(row)
            (runs_dir/f'{label}_seed_{seed}.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
    summary=paired_summary(results,config['seeds'])
    summary.update({'schema_version':1,'run_id':run_id,'seeds':config['seeds'],
                    'configurations':config['configurations'],'episodes':config['episodes'],
                    'timing_scope':'training excludes load/build/checkpoint/evaluation; detailed observer disabled',
                    'path_length_contract':'successful_path_length is null for failed policies; evaluation_attempted_steps is separate'})
    (run_dir/'paired_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    command=' '.join("'"+part.replace("'","''")+"'" if index else part for index,part in enumerate(reproduce))
    (run_dir/'reproduce.ps1').write_text("# Run from repository root; creates a new immutable run.\n"+command+"\nif ($LASTEXITCODE -ne 0) { throw 'Evaluation failed' }\n",encoding='utf-8')
    print(json.dumps({'run_dir':portable(run_dir),**summary['policy_goal_count'],**summary['paired_counts']},indent=2))
    return summary


if __name__=='__main__':main()
