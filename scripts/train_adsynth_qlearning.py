"""Train Tabular Q-learning on ADSynth datasets using the official pipeline with exploration diagnostic studies."""
import argparse
from datetime import datetime, timezone
import hashlib
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter
import uuid
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'src'))

def compute_sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest
from rladpath.data.validator import validate_dataset_schema
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.planning import plan, replay
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.display import truncate4
from rladpath.pipeline import save_q_table_model, load_q_table_model
from rladpath.model_context import environment_context
from rladpath.rewards import reward_contract
from rladpath.paths import source_fingerprint
from rladpath.training.progress_diagnostics import TrainingTrace, summarize_progress


def checkpoint_context(env, dataset_id, scenario_id, checksums, gamma):
    contract = reward_contract(env)
    return {**environment_context(env), 'dataset_id': dataset_id, 'scenario_id': scenario_id,
            'dataset_checksums': checksums, 'gamma': gamma, 'reward_profile': 'R1',
            'reward_configuration_version': contract['version'], 'reward_contract': contract}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Train Q-Learning on ADSynth Scenario")
    parser.add_argument('--dataset-config', type=str,
                        default=str(REPO_ROOT / 'configs/datasets/UP_43e41dd21ecb4860.yaml'),
                        help='Path to dataset YAML config')
    parser.add_argument('--scenario-file', type=str,
                        default=str(REPO_ROOT / 'configs/scenarios/adsynth_multihop_dc.yaml'),
                        help='Path to scenario YAML config')
    parser.add_argument('--action-model-version', type=str, default='a1-capabilities-v2',
                        help='Override action model version')
    parser.add_argument('--episodes', type=int, default=300, help='Number of training episodes')
    parser.add_argument('--seed', type=int, default=42, help='Random seed')
    parser.add_argument('--alpha', type=float, default=0.2, help='Learning rate')
    parser.add_argument('--gamma', type=float, default=0.9, help='Discount factor')
    parser.add_argument('--epsilon-start', type=float, default=1.0, help='Initial epsilon')
    parser.add_argument('--epsilon-min', type=float, default=0.05, help='Minimum epsilon')
    parser.add_argument('--epsilon-decay', type=float, default=0.985, help='Epsilon decay')
    parser.add_argument('--exploration', type=str, choices=['epsilon_greedy', 'count_based', 'type_balanced'],
                        default='epsilon_greedy', help='Exploration policy')
    parser.add_argument('--decay-mode', type=str, choices=['fixed', 'adaptive'],
                        default='fixed', help='Epsilon decay mode')
    parser.add_argument('--horizon', type=int, default=None, help='Max step horizon')
    parser.add_argument('--output-dir', type=str, default=str(REPO_ROOT / 'outputs/adsynth_training'),
                        help='Directory to save trained model')
    parser.add_argument('--planner-seconds', type=float, default=2.)
    parser.add_argument('--max-states', type=int, default=2000)
    parser.add_argument('--candidate-k', type=int, default=3)
    parser.add_argument('--profile', action='store_true')
    parser.add_argument('--study', action='store_true',
                        help='Execute 3-seed exploration ablation study across seeds 42, 43, 44')
    parser.add_argument('--study-strategies', nargs='+',
                        choices=['baseline','count_based','type_balanced','type_balanced_replay',
                                 'adaptive_decay','count_based_adaptive'],
                        default=['baseline','count_based','adaptive_decay','count_based_adaptive'])
    parser.add_argument('--reverse-episode-replay', action='store_true',
                        help='One reverse Bellman pass over each experienced episode')
    return parser.parse_args(argv)


def reproduction_argv(args, action_model_version, horizon):
    def portable(path):
        p = Path(path)
        try:
            return p.resolve().relative_to(REPO_ROOT).as_posix()
        except ValueError:
            return str(p)
    result = ['python','scripts/train_adsynth_qlearning.py','--study']
    for flag,value in [('dataset-config',portable(args.dataset_config)),('scenario-file',portable(args.scenario_file)),
                       ('action-model-version',action_model_version),('horizon',horizon),
                       *[(name,getattr(args,name.replace('-','_'))) for name in
                         ('episodes','seed','alpha','gamma','epsilon-start','epsilon-min','epsilon-decay',
                          'exploration','decay-mode','planner-seconds','max-states','candidate-k')],
                       ('output-dir',portable(args.output_dir))]:
        result.extend(['--'+flag,str(value)])
    result.extend(['--study-strategies',*args.study_strategies])
    if args.profile:
        result.append('--profile')
    if args.reverse_episode_replay:
        result.append('--reverse-episode-replay')
    return result


def powershell_command(argv):
    return ' '.join("'"+value.replace("'","''")+"'" if index else value for index,value in enumerate(argv))


def run_exploration_study(args):
    """Executes the comprehensive exploration ablation study across seeds 42, 43, 44."""
    ds_cfg_path = Path(args.dataset_config)
    if not ds_cfg_path.is_absolute():
        ds_cfg_path = REPO_ROOT / ds_cfg_path
    config = yaml.safe_load(ds_cfg_path.read_text(encoding='utf-8'))
    
    dataset_dir = Path(config['dataset_dir'])
    if not dataset_dir.is_absolute():
        dataset_dir = REPO_ROOT / dataset_dir
    manifest_path = Path(config['manifest'])
    if not manifest_path.is_absolute():
        manifest_path = REPO_ROOT / manifest_path
        
    data = load_dataset(dataset_dir, manifest_path)
    validate_dataset_schema(data)
    action_model_version = args.action_model_version or config.get('action_model_version', 'a1-capabilities-v2')
    G = build_multigraph(data, action_model_version=action_model_version)
    actions = build_action_candidates(G)
    
    scen_path = Path(args.scenario_file)
    if not scen_path.is_absolute():
        scen_path = REPO_ROOT / scen_path
    scenario = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))
    entry, target = validate_scenario(scenario, config['dataset_id'], G, actions)
    goal_spec = resolve_and_validate_goal_spec(scenario, G, entry, target)
    horizon = args.horizon or scenario.get('max_steps', 6)
    goal_mode = scenario.get('goal_mode', 'OBJECT_CONTROL')
    
    env = AttackPathEnv(
        G, actions, entry_node=entry, target_node=target,
        goal_mode=goal_mode, goal_spec=goal_spec, max_steps=horizon,
        action_model_version=action_model_version
    )
    
    seeds = [42, 43, 44]
    strategies = [
        ('baseline', 'epsilon_greedy', 'fixed', False),
        ('count_based', 'count_based', 'fixed', False),
        ('type_balanced', 'type_balanced', 'fixed', False),
        ('type_balanced_replay', 'type_balanced', 'fixed', True),
        ('adaptive_decay', 'epsilon_greedy', 'adaptive', False),
        ('count_based_adaptive', 'count_based', 'adaptive', False)
    ]
    strategies = [row for row in strategies if row[0] in args.study_strategies]
    
    print("================================================================================")
    print("        ADSYNTH EXPLORATION STRATEGY ABLATION STUDY (SEEDS: 42, 43, 44)         ")
    print("================================================================================")
    print(f"Dataset ID   : {config['dataset_id']} (nodes: {len(G)}, edges: {G.number_of_edges()}, catalog: {len(actions)})")
    print(f"Scenario     : {scenario.get('name', 'adsynth_multihop_dc')} (horizon: {horizon} steps)")
    print(f"Episodes/run : {args.episodes} episodes | alpha: {args.alpha} | gamma: {args.gamma}\n")
    
    study_run_id = f"study_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    base_out = Path(args.output_dir)
    if base_out == REPO_ROOT/'outputs/adsynth_training':
        base_out = REPO_ROOT/'outputs/learnability_study'
    run_out_dir = base_out / study_run_id
    run_out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir = run_out_dir / 'checkpoints'
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    dataset_checksums = {p.name: compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}

    summary_by_strategy = {}
    detailed_traces = {}
    eval_and_replay_records = {}
    progress_records = {}
    fingerprint = source_fingerprint()

    for strat_key, strat_expl, strat_decay, reverse_replay in strategies:
        print(f"--- Strategy: {strat_key} (exploration={strat_expl}, decay={strat_decay}, reverse_replay={reverse_replay}) ---")
        summary_by_strategy[strat_key] = {}
        detailed_traces[strat_key] = {}
        eval_and_replay_records[strat_key] = {}
        progress_records[strat_key] = {}

        for seed in seeds:
            agent = QLearningAgent(
                env,
                alpha=args.alpha,
                gamma=args.gamma,
                ep_start=args.epsilon_start,
                ep_min=args.epsilon_min,
                ep_decay=args.epsilon_decay,
                seed=seed,
                exploration_strategy=strat_expl,
                decay_mode=strat_decay,
                reverse_episode_replay=reverse_replay
            )

            t0 = perf_counter()
            hist = agent.train(args.episodes)
            t_train = perf_counter() - t0
            # Independent same-seed rerun for diagnostics; never continue the timed policy.
            observed = QLearningAgent(env.clone(),alpha=args.alpha,gamma=args.gamma,
                ep_start=args.epsilon_start,ep_min=args.epsilon_min,ep_decay=args.epsilon_decay,
                seed=seed,exploration_strategy=strat_expl,decay_mode=strat_decay,
                reverse_episode_replay=reverse_replay)
            trace = TrainingTrace(observed)
            trace_t0 = perf_counter()
            observed_history = observed.train(args.episodes,step_observer=trace)
            trace_seconds = perf_counter()-trace_t0
            if (observed.q_table != agent.q_table or observed_history != hist
                    or observed.rng.getstate() != agent.rng.getstate()):
                raise ValueError('Diagnostic rerun changed learning; timing comparison invalid')

            # Save checkpoint
            context = checkpoint_context(env, config['dataset_id'], scenario.get('name', 'adsynth_multihop_dc'), dataset_checksums, args.gamma)
            context.update(seed=seed, episodes=args.episodes, alpha=args.alpha, epsilon_start=args.epsilon_start,
                           epsilon_min=args.epsilon_min, epsilon_decay=args.epsilon_decay,
                           exploration_strategy=strat_expl, decay_mode=strat_decay,
                           **agent.training_update_metadata(),
                           checkpoint_purpose='inference_only_policy',
                           implementation_fingerprint=fingerprint)
            ckpt_path = ckpt_dir / f"q_table_{strat_key}_seed_{seed}.json"
            save_q_table_model(ckpt_path, agent.q_table, context)
            loaded = QLearningAgent(env.clone(),alpha=args.alpha,gamma=args.gamma,
                                    ep_start=args.epsilon_start,ep_min=args.epsilon_min,
                                    ep_decay=args.epsilon_decay,seed=seed,
                                    exploration_strategy=strat_expl,decay_mode=strat_decay,
                                    reverse_episode_replay=reverse_replay)
            loaded.q_table = load_q_table_model(ckpt_path,loaded.env,expected_metadata=context)
            if loaded.q_table != agent.q_table:
                raise ValueError('Checkpoint changed Q-values')
            before_evaluation = dict(loaded.q_table)
            eval_t0 = perf_counter()
            eval_res = loaded.evaluate(max_steps=horizon)
            t_eval = perf_counter()-eval_t0
            if loaded.q_table != before_evaluation:
                raise ValueError('Evaluation mutated checkpoint Q-values')
            memory_policy = QLearningAgent(env.clone(),exploration_strategy=strat_expl)
            memory_policy.q_table = dict(agent.q_table)
            if memory_policy.evaluate(max_steps=horizon) != eval_res:
                raise ValueError('Checkpoint changed inference policy')
            eval_actions = [a['action_id'] for a in eval_res['actions']]
            rep_res = replay(loaded.env,eval_actions)
            if rep_res['success'] != eval_res['success']:
                raise ValueError('Loaded evaluation disagrees with replay')
            # Resolve the diagnostic path only AFTER training, from scenario evidence.
            reference_path = []
            for specification in scenario.get('expected_actions',[]):
                matches = [aid for aid,action in actions.items()
                           if all(action.get(k)==v for k,v in specification.items())]
                if len(matches)!=1:
                    raise ValueError('Ambiguous diagnostic expected action; no reference path inferred')
                reference_path.append(matches[0])
            progress_records[strat_key][seed] = (
                summarize_progress(env,trace.rows,reference_path,loaded.q_table) if reference_path
                else {'status':'reference_not_supplied','claim':'No reference progress inferred'})
            with gzip.open(run_out_dir/f'decisions_{strat_key}_{seed}.json.gz','wt',encoding='utf-8') as stream:
                json.dump(trace.rows,stream,separators=(',',':'))

            total_steps = sum(h['episode_length'] for h in hist)
            noop_steps = agent.total_noop_steps
            total_random = sum(h.get('random_choices', 0) for h in hist)
            total_exploit = sum(h.get('exploit_choices', 0) for h in hist)
            choices_total = total_random + total_exploit
            random_ratio = total_random / choices_total if choices_total > 0 else 0.0
            exploit_ratio = total_exploit / choices_total if choices_total > 0 else 0.0
            success_count = sum(1 for h in hist if h['success'])
            success_rate = success_count / args.episodes

            res_summary = {
                'seed': seed,
                'strategy': strat_key,
                'exploration': strat_expl,
                'decay_mode': strat_decay,
                'reverse_episode_replay':reverse_replay,
                'unique_states_visited': len(agent.visited_states),
                'total_training_steps': total_steps,
                'noop_steps_count': noop_steps,
                'noop_steps_ratio': noop_steps / total_steps if total_steps > 0 else 0.0,
                'random_choices_count': total_random,
                'exploit_choices_count': total_exploit,
                'random_choices_ratio': random_ratio,
                'exploit_choices_ratio': exploit_ratio,
                'first_success_episode': agent.first_success_episode,
                'success_episodes_count': success_count,
                'success_rate': success_rate,
                'eval_success': eval_res['success'],
                'eval_hops': eval_res['path_length'],
                'eval_termination_reason': eval_res['termination_reason'],
                'eval_total_reward': eval_res['total_reward'],
                'replay_success': rep_res.get('success', False),
                'training_time_seconds': t_train,
                'training_observer_enabled':False,
                'diagnostic_training_time_seconds':trace_seconds,
                'observer_equivalence_verified':True,
                **agent.training_update_metadata(),
                'evaluation_time_seconds': t_eval,
                'checkpoint_path': str(ckpt_path.relative_to(run_out_dir)),
                'checkpoint_q_roundtrip':True,'loaded_policy_equivalent':True,
                'evaluation_from_loaded_checkpoint':True,'evaluation_q_unchanged':True
            }
            summary_by_strategy[strat_key][seed] = res_summary
            detailed_traces[strat_key][seed] = hist
            eval_and_replay_records[strat_key][seed] = {
                'eval_actions': eval_actions,
                'eval_action_details': eval_res['actions'],
                'replay': rep_res
            }

            first_ep_str = str(agent.first_success_episode) if agent.first_success_episode is not None else "None"
            print(f"  Seed {seed}: First Success Ep = {first_ep_str:5s} | Success Rate = {success_count:3d}/{args.episodes} ({success_rate*100:5.1f}%) | "
                  f"|S_visited| = {len(agent.visited_states):4d} | Steps = {total_steps:5d} | "
                  f"Eval Hops = {eval_res['path_length']} ({eval_res['termination_reason']}) | Replay = {rep_res.get('success')} | "
                  f"T_train = {t_train:6.4f}s | T_eval = {t_eval:6.4f}s")
        print()

    # Save artifacts into run_out_dir
    run_config = {
        'study_run_id': study_run_id,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'dataset_id': config['dataset_id'],
        'scenario': scenario.get('name', 'adsynth_multihop_dc'),
        'action_model_version': action_model_version,
        'episodes_per_run': args.episodes,
        'horizon': horizon,
        'alpha': args.alpha,
        'gamma': args.gamma,
        'epsilon_start': args.epsilon_start,
        'epsilon_min': args.epsilon_min,
        'epsilon_decay': args.epsilon_decay,
        'tested_seeds': seeds,
        'dataset_checksums': dataset_checksums,
        'implementation_fingerprint':fingerprint,
        'reward_contract':reward_contract(env),
        'goal_mode':env.goal_mode,'goal_spec':env.goal_spec,
        'dataset_config':str(ds_cfg_path),'scenario_file':str(scen_path),
        'strategies':strategies,
        'training_timing_scope':'train() only, detailed observer disabled; separate fresh same-seed diagnostic rerun',
        'exploration_contract':'type_balanced: uniform legal type then uniform legal action; exploitation unchanged',
        'reverse_replay_contract':'optional one reverse Bellman pass over every experienced episode; no simulated transitions',
        'reproduce_argv':reproduction_argv(args,action_model_version,horizon),
        'reproduce_command':powershell_command(reproduction_argv(args,action_model_version,horizon))
    }
    (run_out_dir / 'run_config.json').write_text(json.dumps(run_config, indent=2), encoding='utf-8')
    (run_out_dir / 'summary.json').write_text(json.dumps(summary_by_strategy, indent=2), encoding='utf-8')
    (run_out_dir / 'eval_and_replay.json').write_text(json.dumps(eval_and_replay_records, indent=2), encoding='utf-8')
    (run_out_dir / 'progress_diagnostics.json').write_text(json.dumps(progress_records,indent=2),encoding='utf-8')

    trace_payload = {
        'run_config': run_config,
        'summary_by_strategy': summary_by_strategy,
        'episode_traces': detailed_traces
    }
    (run_out_dir / 'exploration_trace.json').write_text(json.dumps(trace_payload, indent=2), encoding='utf-8')

    reproduce_script = "# Run from repository root; identical configuration, new run ID.\n"+run_config['reproduce_command']+"\nif ($LASTEXITCODE -ne 0) { throw 'Study failed' }\n"
    (run_out_dir / 'reproduce.ps1').write_text(reproduce_script, encoding='utf-8')

    print(f"Saved complete study run directory: {run_out_dir}")
    return trace_payload


def main():
    args = parse_args()
    if args.study:
        return run_exploration_study(args)
    sys.path.insert(0, str(REPO_ROOT))
    from scripts.benchmark_adsynth_official import run_benchmark
    return run_benchmark(args, include_choke=False)


if __name__ == '__main__':
    main()
