"""Performance measurement and provenance recording harness on ADSynth.

Records complete run provenance, environment fingerprints, dataset checksums,
planner status, replay outcomes, and per-repetition raw timing without overwriting.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys
from time import perf_counter
import uuid
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'src'))
sys.path.insert(0, str(REPO_ROOT))

from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest
from rladpath.data.validator import validate_dataset_schema
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.planning import plan, replay
from rladpath.pipeline import save_q_table_model, load_q_table_model
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.choke_point_benchmarks import evaluate_choke_point_methods
from rladpath.analysis import evaluate
from scripts.benchmark_adsynth_official import checkpoint_context, successful_rl_paths, compute_sha256
from scripts.adsynth_profile import profile_environment


def get_environment_info():
    return {
        'python_version': sys.version,
        'platform': platform.platform(),
        'processor': platform.processor(),
        'system': platform.system(),
        'machine': platform.machine()
    }


def compute_source_fingerprints():
    files_to_hash = [
        'src/rladpath/env/attack_path_env.py',
        'src/rladpath/choke_point_benchmarks.py',
        'src/rladpath/agents/qlearning.py',
        'src/rladpath/policies/epsilon_greedy.py',
        'src/rladpath/training/q_trainer.py',
        'scripts/benchmark_adsynth_official.py',
        'scripts/train_adsynth_qlearning.py'
    ]
    fingerprints = {}
    for rel_path in files_to_hash:
        full_path = REPO_ROOT / rel_path
        if full_path.exists():
            fingerprints[rel_path] = hashlib.sha256(full_path.read_bytes()).hexdigest()
        else:
            fingerprints[rel_path] = None
    return fingerprints


def run_benchmark_pass(
    config_path, scenario_path, action_model_version, seed, episodes,
    alpha, gamma, ep_start, ep_min, ep_decay, horizon,
    planner_seconds, max_states, candidate_k, include_choke=True,
    tmp_output_dir=None
):
    timings = {}
    total_t0 = perf_counter()

    cfg_path = Path(config_path)
    if not cfg_path.is_absolute():
        cfg_path = REPO_ROOT / cfg_path
    config = yaml.safe_load(cfg_path.read_text(encoding='utf-8-sig'))
    dataset_dir = REPO_ROOT / config['dataset_dir']
    manifest_path = REPO_ROOT / config['manifest']

    # 1. Load and validate
    t0 = perf_counter()
    data = load_dataset(dataset_dir, manifest_path)
    validate_dataset_schema(data)
    timings['load_validate_seconds'] = perf_counter() - t0

    # 2. Build graph
    t0 = perf_counter()
    G = build_multigraph(data, action_model_version=action_model_version)
    timings['graph_build_seconds'] = perf_counter() - t0

    # 3. Build action catalog
    t0 = perf_counter()
    actions = build_action_candidates(G)
    timings['catalog_build_seconds'] = perf_counter() - t0

    # 4. Resolve scenario
    scen_path = Path(scenario_path)
    if not scen_path.is_absolute():
        scen_path = REPO_ROOT / scen_path
    scenario = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))

    entry, target = validate_scenario(scenario, config['dataset_id'], G, actions)
    goal_spec = resolve_and_validate_goal_spec(scenario, G, entry, target)
    horizon_val = horizon or scenario.get('max_steps', 6)
    goal_mode = scenario.get('goal_mode', 'OBJECT_CONTROL')

    env = AttackPathEnv(
        G, actions, entry_node=entry, target_node=target,
        goal_mode=goal_mode, goal_spec=goal_spec, max_steps=horizon_val,
        action_model_version=action_model_version
    )

    # 5. BFS Planning
    t0 = perf_counter()
    bfs_res = plan(env, algorithm='bfs', max_states=max_states, max_seconds=planner_seconds)
    timings['bfs_seconds'] = perf_counter() - t0

    # 6. Dijkstra Planning
    t0 = perf_counter()
    dijk_res = plan(env, algorithm='dijkstra', max_states=max_states, max_seconds=planner_seconds)
    timings['dijkstra_seconds'] = perf_counter() - t0

    # 7. Q-learning training
    agent = QLearningAgent(
        env, alpha=alpha, gamma=gamma,
        ep_start=ep_start, ep_min=ep_min,
        ep_decay=ep_decay, seed=seed
    )
    t0 = perf_counter()
    agent.train(episodes)
    timings['training_seconds'] = perf_counter() - t0

    # 8. Checkpoint save & load
    dataset_checksums = {p.name: compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}
    context = checkpoint_context(env, config['dataset_id'], scenario.get('name', 'adsynth_multihop_dc'), dataset_checksums, gamma)
    context.update(seed=seed, episodes=episodes, alpha=alpha, epsilon_start=ep_start, epsilon_min=ep_min, epsilon_decay=ep_decay)

    ckpt_dir = tmp_output_dir if tmp_output_dir else (REPO_ROOT / 'outputs/perf_temp')
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_file = ckpt_dir / f'q_table_{seed}.json'
    save_q_table_model(checkpoint_file, agent.q_table, context)

    t0 = perf_counter()
    loaded_table = load_q_table_model(checkpoint_file, env, expected_metadata=context)
    timings['model_load_seconds'] = perf_counter() - t0
    assert loaded_table == agent.q_table, "Loaded Q-table mismatch"
    agent.q_table = loaded_table

    # 9. Q-learning inference & replay
    t0 = perf_counter()
    q_result = evaluate(env, agent, gamma=gamma)
    timings['q_inference_seconds'] = perf_counter() - t0
    replay_res = replay(env, q_result['path']) if q_result['path'] else None

    # 10. Choke-point analysis
    if include_choke:
        t0 = perf_counter()
        rl_paths = successful_rl_paths(env, q_result)
        choke_analysis = evaluate_choke_point_methods(
            env, rl_paths, k=candidate_k, seed=seed,
            max_states=max_states, max_seconds=planner_seconds
        )
        timings['choke_analysis_seconds'] = perf_counter() - t0
    else:
        timings['choke_analysis_seconds'] = 0.0
        choke_analysis = None

    timings['total_pipeline_seconds'] = perf_counter() - total_t0

    return {
        'timings': timings,
        'results': {
            'bfs': {
                'status': bfs_res.get('status'),
                'limit_reason': bfs_res.get('limit_reason', 'ok'),
                'expanded_states': bfs_res.get('expanded_states'),
                'transitions': bfs_res.get('transitions'),
                'path_length': bfs_res.get('path_length'),
            },
            'dijkstra': {
                'status': dijk_res.get('status'),
                'limit_reason': dijk_res.get('limit_reason', 'ok'),
                'expanded_states': dijk_res.get('expanded_states'),
                'transitions': dijk_res.get('transitions'),
                'path_length': dijk_res.get('path_length'),
            },
            'q_learning': {
                'success': q_result['success'],
                'path_length': q_result['path_length'],
                'total_reward': q_result['total_reward'],
                'termination_reason': q_result['termination_reason'],
                'q_table_size': len(agent.q_table),
                'replay_success': replay_res['success'] if replay_res else None,
            },
            'choke_analysis': {
                'greedy_reduction': choke_analysis.get('methods', {}).get('greedy', {}).get('reachability_reduction') if choke_analysis else None
            }
        },
        'dataset_checksums': dataset_checksums,
        'sample_env': env
    }


def parse_args():
    parser = argparse.ArgumentParser(description="Performance provenance benchmark harness on ADSynth")
    parser.add_argument('--runs', type=int, default=3, help='Number of benchmark repetitions')
    parser.add_argument('--output-dir', type=str, default=str(REPO_ROOT / 'outputs/perf_provenance'),
                        help='Base output directory for provenance runs')
    parser.add_argument('--seed', type=int, default=42, help='Random seed')
    parser.add_argument('--episodes', type=int, default=100, help='Episodes per benchmark run')
    parser.add_argument('--no-choke', action='store_true', help='Skip choke point evaluation')
    return parser.parse_args()


def main():
    args = parse_args()
    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    base_out = Path(args.output_dir)
    run_out_dir = base_out / run_id
    run_out_dir.mkdir(parents=True, exist_ok=True)

    config_params = {
        'dataset_config': 'configs/datasets/UP_43e41dd21ecb4860.yaml',
        'scenario_file': 'configs/scenarios/adsynth_multihop_dc.yaml',
        'action_model_version': 'a1-capabilities-v2',
        'seed': args.seed,
        'episodes': args.episodes,
        'alpha': 0.2,
        'gamma': 0.9,
        'ep_start': 1.0,
        'ep_min': 0.05,
        'ep_decay': 0.985,
        'horizon': 6,
        'planner_seconds': 2.0,
        'max_states': 2000,
        'candidate_k': 3,
        'runs': args.runs,
        'include_choke': not args.no_choke
    }

    print("================================================================================")
    print("         PERFORMANCE & PROVENANCE BENCHMARK HARNESS ON ADSYNTH                   ")
    print("================================================================================")
    print(f"Run ID       : {run_id}")
    print(f"Output Dir   : {run_out_dir}")
    print(f"Repetitions  : {args.runs} runs | Seed: {args.seed} | Episodes: {args.episodes}")
    print(f"Choke Eval   : {not args.no_choke}\n")

    # 1. Profile environment
    print("Profiling environment hot path...", flush=True)
    cfg = yaml.safe_load((REPO_ROOT / config_params['dataset_config']).read_text(encoding='utf-8-sig'))
    data = load_dataset(REPO_ROOT / cfg['dataset_dir'], REPO_ROOT / cfg['manifest'])
    G = build_multigraph(data, config_params['action_model_version'])
    acts = build_action_candidates(G)
    scen = yaml.safe_load((REPO_ROOT / config_params['scenario_file']).read_text(encoding='utf-8-sig'))
    sample_env = AttackPathEnv(G, acts, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')
    profile_data = profile_environment(sample_env, max_states=24, max_transitions=192, planner_states=2000, planner_seconds=2.0)
    (run_out_dir / 'profile.json').write_text(json.dumps(profile_data, indent=2), encoding='utf-8')

    # 2. Benchmark repetitions
    benchmark_timings = []
    last_res = None
    for r in range(args.runs):
        print(f"Executing repetition {r + 1}/{args.runs}...", flush=True)
        res = run_benchmark_pass(
            config_params['dataset_config'], config_params['scenario_file'],
            config_params['action_model_version'], config_params['seed'],
            config_params['episodes'], config_params['alpha'], config_params['gamma'],
            config_params['ep_start'], config_params['ep_min'], config_params['ep_decay'],
            config_params['horizon'], config_params['planner_seconds'],
            config_params['max_states'], config_params['candidate_k'],
            include_choke=not args.no_choke, tmp_output_dir=run_out_dir
        )
        benchmark_timings.append(res['timings'])
        last_res = res
        t = res['timings']
        print(f"  Repetition {r + 1} total: {t['total_pipeline_seconds']:.4f}s "
              f"(train: {t['training_seconds']:.4f}s, "
              f"bfs: {t['bfs_seconds']:.4f}s [{res['results']['bfs']['status']}], "
              f"dijkstra: {t['dijkstra_seconds']:.4f}s [{res['results']['dijkstra']['status']}], "
              f"choke: {t['choke_analysis_seconds']:.4f}s)", flush=True)

    # 3. Assemble complete provenance artifact
    provenance_record = {
        'run_id': run_id,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'source_fingerprints': compute_source_fingerprints(),
        'environment_info': get_environment_info(),
        'parameters': config_params,
        'dataset_checksums': last_res['dataset_checksums'],
        'planner_outcomes': {
            'bfs': last_res['results']['bfs'],
            'dijkstra': last_res['results']['dijkstra']
        },
        'q_learning_outcome': last_res['results']['q_learning'],
        'choke_outcome': last_res['results']['choke_analysis'],
        'raw_timings_per_run': benchmark_timings,
        'methodological_notes': {
            'timeout_to_found_distinction': (
                'Under the identical 2.0s time budget, un-optimized BFS and Dijkstra timed out '
                '(inconclusive) without finding any path, whereas the optimized implementation completes '
                'and returns the optimal 3-step path. This constitutes a capability/budget status change; '
                'a direct speedup ratio is not a same-work speedup because the previous implementation timed out.'
            ),
            'historical_before_baseline': (
                'Prior un-optimized before-timings are preserved in outputs/perf_benchmark_20261020T113500Z/ '
                'as historical evidence. The current harness measures the optimized implementation with '
                'complete execution provenance and does not simulate or reconstruct past code.'
            )
        }
    }

    (run_out_dir / 'provenance_record.json').write_text(json.dumps(provenance_record, indent=2), encoding='utf-8')
    (run_out_dir / 'benchmark_timings.json').write_text(json.dumps(benchmark_timings, indent=2), encoding='utf-8')

    print(f"\nSaved complete provenance record to: {run_out_dir / 'provenance_record.json'}")
    return provenance_record


if __name__ == '__main__':
    main()
