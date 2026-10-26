"""Official ADSynth Benchmark Runner.

Orchestrates classical planners (BFS, Dijkstra) and Tabular Q-learning on ADSynth datasets
using the official rladpath system pipeline. Performs truthful choke-point analysis and
semantic remediation validation on graph clones.
"""
import argparse
import hashlib
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter
import uuid
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'src'))
sys.path.insert(0, str(REPO_ROOT))

from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest, compute_sha256
from rladpath.data.validator import validate_dataset_schema
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.planning import plan, replay
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.choke_point_benchmarks import evaluate_choke_point_methods
from rladpath.security import remediate
from rladpath.paths import source_fingerprint
from rladpath.display import truncate4
from rladpath.pipeline import save_q_table_model, load_q_table_model
from rladpath.model_context import environment_context
from rladpath.rewards import reward_contract
from rladpath.analysis import evaluate
from scripts.adsynth_profile import profile_environment


def checkpoint_context(env, dataset_id, scenario_id, checksums, gamma):
    contract = reward_contract(env)
    return {**environment_context(env), 'dataset_id':dataset_id, 'scenario_id':scenario_id,
            'dataset_checksums':checksums,'gamma':gamma,'reward_profile':'R1',
            'reward_configuration_version':contract['version'],'reward_contract':contract}


def successful_rl_paths(env, result):
    if not result['success']:
        return []
    path = result['path']
    if not replay(env,path)['success']:
        raise ValueError('Successful RL path failed replay')
    return [path]



def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Unified ADSynth Multi-Hop Attack & Choke-Point Benchmark"
    )
    parser.add_argument(
        '--dataset-config',
        type=str,
        default=str(REPO_ROOT / 'configs/datasets/UP_43e41dd21ecb4860.yaml'),
        help='Path to dataset YAML config or dataset ID'
    )
    parser.add_argument(
        '--scenario-file',
        type=str,
        default=str(REPO_ROOT / 'configs/scenarios/adsynth_multihop_dc.yaml'),
        help='Path to scenario YAML config'
    )
    parser.add_argument('--action-model-version', type=str, default=None,
                        help='Override action model version (e.g. a1-capabilities-v2 or a3-capabilities-v2)')
    parser.add_argument('--seed', type=int, default=42, help='Random seed for training')
    parser.add_argument('--episodes', type=int, default=300, help='Q-learning training episodes')
    parser.add_argument('--alpha', type=float, default=0.2, help='Q-learning learning rate')
    parser.add_argument('--gamma', type=float, default=0.9, help='Q-learning discount factor')
    parser.add_argument('--epsilon-start', type=float, default=1.0, help='Q-learning initial epsilon')
    parser.add_argument('--epsilon-min', type=float, default=0.05, help='Q-learning minimum epsilon')
    parser.add_argument('--epsilon-decay', type=float, default=0.985, help='Q-learning epsilon decay')
    parser.add_argument('--exploration', type=str, choices=['epsilon_greedy', 'count_based', 'type_balanced'],
                        default='epsilon_greedy', help='Q-learning exploration strategy')
    parser.add_argument('--decay-mode', type=str, choices=['fixed', 'adaptive'],
                        default='fixed', help='Q-learning epsilon decay schedule mode')
    parser.add_argument('--horizon', type=int, default=None, help='Max step horizon (defaults to scenario max_steps or 6)')
    parser.add_argument('--planner-seconds', type=float, default=2.0, help='Planner timeout per method')
    parser.add_argument('--max-states', type=int, default=2000, help='Max states to expand in planners')
    parser.add_argument('--candidate-k', type=int, default=3, help='Number of candidate interventions to evaluate')
    parser.add_argument('--profile', action='store_true', help='Separate bounded state and planner diagnostic (outside benchmark timing)')
    parser.add_argument('--reverse-episode-replay', action='store_true',
                        help='One reverse Bellman pass over each experienced episode')
    parser.add_argument(
        '--output-dir',
        type=str,
        default=str(REPO_ROOT / 'outputs/adsynth_benchmarks'),
        help='Directory to save benchmark run artifacts'
    )
    return parser.parse_args(argv)


def run_benchmark(args, *, include_choke=True):
    start_time = perf_counter()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    out_dir = Path(args.output_dir) / run_id
    out_dir.mkdir(parents=True, exist_ok=False)

    # 1. Load Dataset Config & Manifest
    cfg_path = Path(args.dataset_config)
    if not cfg_path.is_absolute():
        cfg_path = REPO_ROOT / cfg_path
    if not cfg_path.exists():
        # Check if dataset ID was passed
        candidate = REPO_ROOT / f'configs/datasets/{args.dataset_config}.yaml'
        if candidate.exists():
            cfg_path = candidate
        else:
            raise FileNotFoundError(f"Dataset config not found: {args.dataset_config}")

    config = yaml.safe_load(cfg_path.read_text(encoding='utf-8-sig'))
    dataset_dir = REPO_ROOT / config['dataset_dir']
    manifest_path = REPO_ROOT / config['manifest']
    manifest = read_manifest(manifest_path)

    # 2. Load and Validate Data
    load_t0 = perf_counter()
    data = load_dataset(dataset_dir, manifest_path)
    validate_dataset_schema(data)
    load_time = perf_counter() - load_t0

    # 3. Build Graph and Action Catalog
    action_model_version = args.action_model_version or config.get('action_model_version', 'a1-capabilities-v2')
    graph_t0 = perf_counter()
    G = build_multigraph(data, action_model_version=action_model_version)
    graph_time = perf_counter() - graph_t0
    catalog_t0 = perf_counter()
    actions = build_action_candidates(G)
    catalog_time = perf_counter() - catalog_t0

    # 4. Resolve Scenario
    scen_path = Path(args.scenario_file)
    if not scen_path.is_absolute():
        scen_path = REPO_ROOT / scen_path
    scenario = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))

    entry, target = validate_scenario(scenario, config['dataset_id'], G, actions)
    goal_spec = resolve_and_validate_goal_spec(scenario, G, entry, target)
    horizon = args.horizon or scenario.get('max_steps', 6)
    goal_mode = scenario.get('goal_mode', 'OBJECT_CONTROL')

    print("=========================================================")
    print("      OFFICIAL ADSYNTH MULTI-HOP ATTACK BENCHMARK        ")
    print("=========================================================")
    print(f"Run ID      : {run_id}")
    print(f"Dataset ID  : {config['dataset_id']} (action_model: {action_model_version})")
    print(f"Source User : {G.nodes[entry].get('name', entry)} ({entry})")
    print(f"Target Goal : {G.nodes[target].get('name', target)} ({target})")
    print(f"Goal Mode   : {goal_mode} | Horizon: {horizon} steps")
    print(f"Graph Size  : {len(G)} nodes, {G.number_of_edges()} edges, {len(actions)} actions\n")

    # 5. Shared Environment Factory
    env = AttackPathEnv(
        G, actions, entry_node=entry, target_node=target,
        goal_mode=goal_mode, goal_spec=goal_spec, max_steps=horizon,
        action_model_version=action_model_version
    )

    # 6. Evaluate Classical Planners (BFS & Dijkstra)
    print("--- 1. Evaluating Classical Planners (BFS & Dijkstra) ---")
    t0 = perf_counter()
    bfs_res = plan(env, algorithm='bfs', max_states=args.max_states, max_seconds=args.planner_seconds)
    bfs_time = perf_counter() - t0
    print(f"  BFS Status     : {bfs_res.get('status')} ({bfs_res.get('limit_reason', 'ok')}) in {bfs_time:.4f}s")
    print(f"  BFS Expanded   : {bfs_res.get('expanded_states')} states, transitions: {bfs_res.get('transitions')}")
    if bfs_res.get('status') == 'found':
        print(f"  BFS Path Length: {bfs_res.get('path_length')} steps")

    t0 = perf_counter()
    dijk_res = plan(env, algorithm='dijkstra', max_states=args.max_states, max_seconds=args.planner_seconds)
    dijk_time = perf_counter() - t0
    print(f"  Dijkstra Status: {dijk_res.get('status')} ({dijk_res.get('limit_reason', 'ok')}) in {dijk_time:.4f}s")
    print(f"  Dijkstra Exp.  : {dijk_res.get('expanded_states')} states, transitions: {dijk_res.get('transitions')}")
    if dijk_res.get('status') == 'found':
        print(f"  Dijkstra Path  : {dijk_res.get('path_length')} steps")

    # 7. Train Tabular Q-Learning Agent
    print("\n--- 2. Training Tabular Q-Learning Agent ---")
    agent = QLearningAgent(
        env, alpha=args.alpha, gamma=args.gamma,
        ep_start=args.epsilon_start, ep_min=args.epsilon_min,
        ep_decay=args.epsilon_decay, seed=args.seed,
        exploration_strategy=getattr(args, 'exploration', 'epsilon_greedy'),
        decay_mode=getattr(args, 'decay_mode', 'fixed'),
        reverse_episode_replay=getattr(args,'reverse_episode_replay',False)
    )
    t0 = perf_counter()
    agent.train(args.episodes)
    train_time = perf_counter() - t0
    print(f"  Training finished: {args.episodes} episodes in {train_time:.2f}s")
    print(f"  Q-table size: {len(agent.q_table)} state-action pairs")

    # 8. Evaluate Learned Policy (Greedy Rollout, epsilon=0)
    print("\n--- 3. Evaluating Learned Policy (Greedy Rollout) ---")
    dataset_checksums = {p.name:compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}
    context = checkpoint_context(env, config['dataset_id'], scenario.get('scenario_id') or scenario.get('name','adsynth_multihop_dc'),dataset_checksums,args.gamma)
    context.update(seed=args.seed, episodes=args.episodes, alpha=args.alpha, epsilon_start=args.epsilon_start,
                   epsilon_min=args.epsilon_min, epsilon_decay=args.epsilon_decay,
                   exploration_strategy=args.exploration, decay_mode=args.decay_mode,
                   **agent.training_update_metadata(),
                   checkpoint_purpose='inference_only_policy')
    save_q_table_model(out_dir/'q_table.json',agent.q_table,context)
    model_load_t0 = perf_counter()
    loaded = load_q_table_model(out_dir/'q_table.json',env,expected_metadata=context)
    model_load_time = perf_counter()-model_load_t0
    if loaded != agent.q_table: raise ValueError('Checkpoint round-trip mismatch')
    agent.q_table = loaded
    t0 = perf_counter()
    q_result = evaluate(env,agent,gamma=args.gamma)
    inference_time = perf_counter()-t0
    q_path, q_success, total_return = q_result['path'], q_result['success'], q_result['total_reward']
    replay_res = replay(env,q_path)

    # 9. Truthful Choke-Point Analysis & Semantic Remediation Verification
    print("\n--- 4. Truthful Choke-Point Analysis & Remediation Verification ---", flush=True)
    rl_paths = successful_rl_paths(env,q_result)
    choke_analysis = evaluate_choke_point_methods(env, rl_paths, k=args.candidate_k, seed=args.seed,
        max_states=args.max_states,max_seconds=args.planner_seconds) if include_choke else {'methods':{},'status':'not_requested'}

    print("  Choke-Point Benchmark Results:")
    print(f"  {'Method':25s} | {'Applied':7s} | {'Reach After':11s} | {'Reduction':9s} | {'Time (s)':8s}")
    print("  " + "-" * 70)
    for m_name, m_data in choke_analysis.get('methods', {}).items():
        reach_after_str = "None" if m_data['reachable_after'] is None else str(m_data['reachable_after'])
        reduc_str = "None" if m_data['reachability_reduction'] is None else truncate4(m_data['reachability_reduction'])
        print(f"  {m_name:25s} | {m_data['candidates_applied']:7d} | {reach_after_str:11s} | {reduc_str:9s} | {m_data['analysis_time_display']:8s}")

    remediation_verification = {
        'methods_summary': {
            m_name: {
                'candidates_selected': m_data['candidates_selected'],
                'candidates_applied': m_data['candidates_applied'],
                'top_candidates': m_data['top_candidates'],
                'reachable_before': m_data['reachable_before'],
                'reachable_after': m_data['reachable_after'],
                'reachability_reduction': m_data['reachability_reduction'],
                'confirmed_blocked_pairs': m_data['confirmed_blocked_pairs'],
                'post_status': m_data['after'].get('status'),
                'analysis_time_seconds': m_data['analysis_time_seconds']
            }
            for m_name, m_data in choke_analysis.get('methods', {}).items()
        }
    }

    # 10. Persist Full Run Artifacts
    total_time = perf_counter() - start_time
    dataset_checksums = {
        p.name: compute_sha256(p) for p in sorted(dataset_dir.glob('*.json'))
        if p.name != 'manifest.json'
    }

    metadata = {
        **context,
        'schema_version': 2,
        'run_id': run_id,
        'dataset_id': config['dataset_id'],
        'scenario_id': context['scenario_id'],
        'goal_mode': goal_mode,
        'goal_spec': goal_spec,
        'action_catalog_version': action_model_version,
        'seed': args.seed,
        'episodes': args.episodes,
        'horizon': horizon,
        'dataset_checksums': dataset_checksums,
        'implementation_fingerprint': source_fingerprint(),
        'planner_limits':{'max_states':args.max_states,'max_seconds':args.planner_seconds},
        'dijkstra_cost_config':{'version':'unit-action-v1','units':'modeled action','by_type':{}},
        'graph_sha256':hashlib.sha256(json.dumps({'nodes':sorted(G.nodes(data=True)), 'edges':sorted(G.edges(keys=True,data=True))},sort_keys=True).encode()).hexdigest(),
        'action_catalog_sha256':hashlib.sha256(json.dumps(actions,sort_keys=True).encode()).hexdigest(),
        'action_types':dict(Counter(a['type'] for a in actions.values())),
        'source_provenance':manifest.get('provenance'),
        'checkpoint_roundtrip_verified':True,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'timing': {
            'load_seconds': load_time,
            'graph_build_seconds': graph_time, 'catalog_seconds':catalog_time,
            'model_load_seconds':model_load_time,'q_inference_seconds':inference_time,
            'bfs_seconds': bfs_time,
            'dijkstra_seconds': dijk_time,
            'training_seconds': train_time,
            'total_benchmark_seconds': total_time
        }
    }

    benchmark_report = {
        'metadata': metadata,
        'algorithms': {
            'bfs': bfs_res,
            'dijkstra': dijk_res,
            'q_learning': {
                'success': q_success,
                'total_return': total_return,
                'path_length': len(q_path),
                'path': q_path,
                'replay': replay_res, 'evaluation':q_result
            }
        },
        'choke_point_analysis': choke_analysis,
        'remediation_verification': remediation_verification
    }

    def save_json(name, val):
        (out_dir / name).write_text(json.dumps(val, indent=2, ensure_ascii=False), encoding='utf-8')

    save_json('run_metadata.json', metadata)
    save_json('training_history.json', agent.history)
    save_json('benchmark_report.json', benchmark_report)
    save_json('choke_ranking_comparison.json', choke_analysis)
    save_json('remediation_verification.json', remediation_verification)
    if getattr(args,'profile',False):
        save_json('performance_profile.json', profile_environment(env,planner_states=args.max_states,
                  planner_seconds=args.planner_seconds))

    print(f"\nArtifacts saved to: {out_dir}")
    return benchmark_report


if __name__ == '__main__':
    args = parse_args()
    run_benchmark(args)
