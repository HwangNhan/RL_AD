"""Locked same-task benchmark: BFS, unit-action Dijkstra, and one published RL policy configuration."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter
import uuid
import yaml

REPO_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO_ROOT/'src'))

from rladpath.actions.action_model import build_action_candidates
from rladpath.agents.qlearning import QLearningAgent
from rladpath.choke_point_benchmarks import evaluate_choke_point_methods
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import compute_sha256
from rladpath.data.validator import validate_dataset_schema
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.graph.capability_graph import build_multigraph
from rladpath.paths import source_fingerprint
from rladpath.pipeline import load_q_table_model
from rladpath.planning import plan,replay
from rladpath.scenarios import validate_scenario,resolve_and_validate_goal_spec

CORE_FILES=('src/rladpath/agents/qlearning.py','src/rladpath/policies/epsilon_greedy.py',
    'src/rladpath/env/attack_path_env.py','src/rladpath/actions/action_model.py',
    'src/rladpath/planning.py','src/rladpath/rewards.py','src/rladpath/domain/state.py',
    'src/rladpath/pipeline.py')


def sha_json(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def portable(path):
    path=Path(path).resolve()
    try:return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:return str(path)


def load_locked(path):
    value=yaml.safe_load(Path(path).read_text(encoding='utf-8-sig'))
    required={'schema_version','benchmark_id','status','dataset_config','scenario_file','candidate_cohort',
        'candidate_configuration','candidate_seeds','action_model_version','horizon','planner_limits',
        'dijkstra_cost','candidate_k','claims'}
    if not isinstance(value,dict) or set(value)!=required or value['schema_version']!=1 or value['status']!='locked_before_run':
        raise ValueError('Benchmark protocol must be exact schema 1 and locked before run')
    if value['candidate_configuration']!='B' or value['candidate_seeds']!=list(range(120,140)):
        raise ValueError('Benchmark must use the entire pre-registered B cohort')
    if value['action_model_version']!='a3-capabilities-v2' or value['horizon']!=6:
        raise ValueError('Benchmark A3/horizon contract mismatch')
    if value['planner_limits']!={'max_states':2000,'max_seconds':2.0}:
        raise ValueError('Planner limits differ from the declared baseline')
    if value['dijkstra_cost']!={'version':'unit-action-v1','units':'modeled action','by_type':{}}:
        raise ValueError('Dijkstra must use published unit-action-v1 cost')
    return value


def main(argv=None):
    parser=argparse.ArgumentParser(description='Locked ADSynth BFS/Dijkstra/RL candidate benchmark')
    parser.add_argument('--benchmark-config',default='configs/evaluation/adsynth_candidate_benchmark_a1_10.yaml')
    parser.add_argument('--output-dir',default='outputs/a3_candidate_benchmark_20261020')
    args=parser.parse_args(argv)
    config_path=Path(args.benchmark_config)
    if not config_path.is_absolute():config_path=REPO_ROOT/config_path
    config=load_locked(config_path)
    cohort=REPO_ROOT/config['candidate_cohort']
    cohort_protocol=json.loads((cohort/'protocol_locked.json').read_text(encoding='utf-8'))
    cohort_summary=json.loads((cohort/'paired_summary.json').read_text(encoding='utf-8'))
    if cohort_summary['seeds']!=config['candidate_seeds']:
        raise ValueError('Candidate cohort seed mismatch')
    current_fingerprint=source_fingerprint();training_files=cohort_protocol['source_fingerprint']['files']
    core_drift={name:{'training':training_files.get(name),'benchmark':current_fingerprint['files'].get(name)}
                for name in CORE_FILES if training_files.get(name)!=current_fingerprint['files'].get(name)}
    if core_drift:
        raise ValueError(f'Learning/planning core drift since candidate training: {core_drift}')

    dataset_config_path=REPO_ROOT/config['dataset_config'];scenario_path=REPO_ROOT/config['scenario_file']
    dataset_config=yaml.safe_load(dataset_config_path.read_text(encoding='utf-8-sig'))
    dataset_dir=REPO_ROOT/dataset_config['dataset_dir'];manifest_path=REPO_ROOT/dataset_config['manifest']
    data=load_dataset(dataset_dir,manifest_path);validate_dataset_schema(data)
    graph=build_multigraph(data,action_model_version=config['action_model_version']);actions=build_action_candidates(graph)
    scenario=yaml.safe_load(scenario_path.read_text(encoding='utf-8-sig'))
    entry,target=validate_scenario(scenario,dataset_config['dataset_id'],graph,actions)
    goal=resolve_and_validate_goal_spec(scenario,graph,entry,target)
    env=AttackPathEnv(graph,actions,entry,target,config['horizon'],scenario.get('goal_mode','OBJECT_CONTROL'),
                      goal,config['action_model_version'])
    dataset_checksums={p.name:compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name!='manifest.json'}
    if dataset_checksums!=cohort_protocol['dataset_checksums']:
        raise ValueError('Dataset changed since candidate training')
    graph_hash=sha_json({'nodes':sorted(graph.nodes(data=True)),'edges':sorted(graph.edges(keys=True,data=True))})
    action_hash=sha_json(actions)
    if graph_hash!=cohort_protocol['graph_sha256'] or action_hash!=cohort_protocol['action_catalog_sha256']:
        raise ValueError('Graph/action catalog changed since candidate training')

    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
    output_root=Path(args.output_dir);output_root=output_root if output_root.is_absolute() else REPO_ROOT/output_root
    run_dir=output_root/run_id;run_dir.mkdir(parents=True,exist_ok=False)
    reproduce=['python','scripts/benchmark_adsynth_candidate.py','--benchmark-config',portable(config_path),
               '--output-dir',portable(output_root)]
    protocol={'schema_version':1,'status':'locked_before_benchmark','run_id':run_id,'locked_config':config,
        'locked_config_sha256':compute_sha256(config_path),'candidate_cohort_protocol_sha256':compute_sha256(cohort/'protocol_locked.json'),
        'candidate_cohort_summary_sha256':compute_sha256(cohort/'paired_summary.json'),
        'dataset_checksums':dataset_checksums,'graph_sha256':graph_hash,'action_catalog_sha256':action_hash,
        'training_source_fingerprint':cohort_protocol['source_fingerprint'],'benchmark_source_fingerprint':current_fingerprint,
        'core_files_verified_unchanged':list(CORE_FILES),'created_utc':datetime.now(timezone.utc).isoformat(),
        'reproduce_argv':reproduce,'claim_scope':config['claims']}
    (run_dir/'protocol_locked.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')

    planners={}
    for algorithm in ('bfs','dijkstra'):
        started=perf_counter();result=plan(env,algorithm=algorithm,
            cost_config=config['dijkstra_cost'] if algorithm=='dijkstra' else None,**config['planner_limits'])
        wall=perf_counter()-started
        path=result.get('path') or []
        replay_result=replay(env,path) if result['status']=='found' else None
        if result['status']=='found' and not replay_result['success']:
            raise ValueError(f'{algorithm} found path failed replay')
        planners[algorithm]={**result,'wall_seconds':wall,'successful_path_length':result['path_length'] if result['status']=='found' else None,
                             'replay':replay_result,'cost_config':config['dijkstra_cost'] if algorithm=='dijkstra' else {'version':'unweighted-bfs-v1'}}

    prior_by_seed={pair['seed']:pair['B'] for pair in cohort_summary['pairs']}
    rl=[];successful_paths=[]
    for seed in config['candidate_seeds']:
        checkpoint=cohort/'checkpoints'/f'B_seed_{seed}.json'
        model=json.loads(checkpoint.read_text(encoding='utf-8'));metadata=model['training_metadata']
        expected=prior_by_seed[seed]
        if metadata['seed']!=seed or metadata['reverse_episode_replay'] is not True or metadata['exploration_strategy']!='type_balanced':
            raise ValueError(f'Candidate checkpoint contract mismatch for seed {seed}')
        agent=QLearningAgent(env.clone(),alpha=metadata['alpha'],gamma=metadata['gamma'],
            ep_start=metadata['epsilon_start'],ep_min=metadata['epsilon_min'],ep_decay=metadata['epsilon_decay'],
            seed=seed,exploration_strategy='type_balanced',decay_mode=metadata['decay_mode'],reverse_episode_replay=True)
        agent.q_table=load_q_table_model(checkpoint,agent.env,expected_metadata=metadata)
        before=dict(agent.q_table);started=perf_counter();evaluation=agent.evaluate(config['horizon']);inference_seconds=perf_counter()-started
        if agent.q_table!=before:raise ValueError('RL inference mutated checkpoint')
        path=[row['action_id'] for row in evaluation['actions']];replay_result=replay(agent.env,path)
        if replay_result['success']!=evaluation['success']:raise ValueError('RL evaluation/replay mismatch')
        if evaluation['success'] and replay_result['success']:successful_paths.append(path)
        if evaluation['success']!=expected['greedy_success'] or (evaluation['path_length'] if evaluation['success'] else None)!=expected['successful_path_length']:
            raise ValueError('Candidate result changed from locked cohort')
        rl.append({'seed':seed,'checkpoint':portable(checkpoint),'checkpoint_sha256':compute_sha256(checkpoint),
            'status':'found' if evaluation['success'] else 'not_found_within_policy_horizon',
            'success':evaluation['success'],'successful_path_length':evaluation['path_length'] if evaluation['success'] else None,
            'attempted_steps':evaluation['path_length'],'termination_reason':evaluation['termination_reason'],
            'total_reward':evaluation['total_reward'],'path':path,'path_details':evaluation['actions'],
            'replay':replay_result,'inference_seconds':inference_seconds,
            'training_seconds':expected['training_seconds'],'environment_steps':expected['environment_steps'],
            'total_q_updates':expected['total_q_updates']})

    choke=evaluate_choke_point_methods(env,successful_paths,k=config['candidate_k'],seed=config['candidate_seeds'][0],
                                       **config['planner_limits'])
    if choke['methods']['rl_derived']['candidates_selected'] and not successful_paths:
        raise ValueError('RL-derived ranking used no replayed RL paths')
    planner_conclusive=all(planners[name]['status'] in ('found','unreachable') for name in planners)
    comparison={'schema_version':1,'dataset_id':dataset_config['dataset_id'],'scenario_id':scenario.get('name'),
        'entry_node':entry,'target_node':target,'goal_mode':env.goal_mode,'goal_spec':env.goal_spec,'horizon':env.max_steps,
        'planner_limits':config['planner_limits'],'algorithms':{'bfs':planners['bfs'],'dijkstra':planners['dijkstra'],
        'q_learning':{'published_configuration':{'exploration':'type_balanced','reverse_episode_replay':True,'reverse_replay_passes':1,
            'episodes':300,'alpha':0.2,'gamma':0.9,'epsilon_start':1.0,'epsilon_min':0.05,'epsilon_decay':0.985},
            'candidate_selection':'all pre-registered B checkpoints; no best-run filtering','policy_goal_count':sum(row['success'] for row in rl),
            'policy_count':len(rl),'successful_path_lengths':[row['successful_path_length'] for row in rl if row['success']],
            'runs':rl}},'comparison_claim':('descriptive_same_task_comparison' if planner_conclusive else
            'planner_inconclusive_no_RL_superiority_claim'),'planner_conclusive':planner_conclusive,
        'timing_contract':'RL training and inference separate; planner wall time includes search only; Q update budget differs from planner expansions',
        'choke_point_artifact':'choke_point_analysis.json'}
    (run_dir/'benchmark_report.json').write_text(json.dumps(comparison,indent=2),encoding='utf-8')
    (run_dir/'choke_point_analysis.json').write_text(json.dumps(choke,indent=2),encoding='utf-8')
    command=' '.join("'"+part.replace("'","''")+"'" if i else part for i,part in enumerate(reproduce))
    (run_dir/'reproduce.ps1').write_text("# Run from repository root; creates a new immutable benchmark.\n"+command+"\nif ($LASTEXITCODE -ne 0) { throw 'Benchmark failed' }\n",encoding='utf-8')
    print(json.dumps({'run_dir':portable(run_dir),'bfs':planners['bfs']['status'],'dijkstra':planners['dijkstra']['status'],
                      'rl_found':sum(row['success'] for row in rl),'rl_total':len(rl),'comparison_claim':comparison['comparison_claim']},indent=2))
    return comparison


if __name__=='__main__':main()
