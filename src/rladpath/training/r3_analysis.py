"""Production orchestration for one scoped R3 dataset/task analysis."""
from __future__ import annotations

import copy
import csv
import json
import math
import statistics
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, Iterable

from rladpath.planning import plan, replay
from rladpath.actions.evidence import action_evidence
from rladpath.policies.baseline_policies import (
    TrainedQLearningPolicy,
    evaluate_policy_stochastic,
    replay_stochastic_trace,
)
from rladpath.training.q_trainer import train_q_learning
from rladpath.training.security_model import decode_model, digest, encode_model
from rladpath.security import rank_choke_points, remediate, analysis_scope
from rladpath.actions.evidence import action_dependency
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.domain.security_state import SecurityAwareState


LIMITATIONS = [
    'Designed probabilities are not empirically calibrated.',
    'Windows events establish observability, not detection probability.',
    'Results are scoped to one dataset/task/goal/horizon.',
    'No exploit is executed.',
    'No general RL superiority claim is made from one task.',
]


def _action_evidence(env, action_id, state):
    action = dict(env.actions_dict[action_id])
    action.setdefault('id', action_id)
    action.setdefault('capability', action.get('action_type', action.get('type')))
    return action_evidence(env.G, action, state.ad_state)


def _score_expected_path(env, path, gamma: float) -> Dict[str, Any]:
    """Score a planner path with the same R3 reward contract, without sampling."""
    state = env.initial_state()
    rewards = []
    evidence = []
    effort = 0.0
    survival = 1.0
    termination_reason = 'goal' if env.is_goal(state) else 'incomplete'
    for depth, action_id in enumerate(path):
        if action_id not in env.legal_actions(state):
            raise ValueError('Planner path contains an action that is illegal under R3 state semantics')
        evidence.append(_action_evidence(env, action_id, state))
        params = env.get_action_params(action_id)
        effort += params.effort_cost
        survival *= 1.0 - params.detection_probability
        state, reward, done, info = env.expected_transition(state, action_id)
        rewards.append(reward)
        termination_reason = 'goal' if info.get('is_goal') else 'horizon' if done else 'incomplete'
        if done and depth + 1 < len(path):
            raise ValueError('Planner path continues after an R3 terminal state')
    success = env.is_goal(state)
    return {
        'valid': success,
        'success': success,
        'total_reward': math.fsum(rewards),
        'discounted_return': math.fsum((gamma ** i) * reward for i, reward in enumerate(rewards)),
        'gamma': gamma,
        'total_cost': effort,
        'detection_exposure': 1.0 - survival,
        'termination_reason': termination_reason,
        'action_evidence': evidence,
        'reward_semantics': 'expected_transition_R3_SECURITY_AWARE_V1',
    }


def _planner_result(env, algorithm: str, max_states: int, max_seconds: float, gamma: float) -> Dict[str, Any]:
    costs = None
    if algorithm == 'dijkstra':
        costs = {
            'version': 'r3-declared-effort-v1',
            'units': 'designed ordinal effort',
            'by_action': {
                action_id: env.get_action_params(action_id).effort_cost
                for action_id in env.action_ids
            },
        }
    result = plan(
        env.base_env, algorithm=algorithm, cost_config=costs,
        max_states=max_states, max_seconds=max_seconds,
    )
    result['objective'] = (
        'minimum action count' if algorithm == 'bfs'
        else 'minimum declared additive effort cost'
    )
    result['limits'] = {'max_states': max_states, 'max_seconds': max_seconds}
    result['replay'] = None
    result['score'] = None
    if result['status'] == 'found':
        validation = replay(env.base_env, result['path'])
        if not validation['success']:
            raise ValueError(f'{algorithm} reported found but deterministic replay failed')
        result['replay'] = validation
        result['score'] = _score_expected_path(env, result['path'], gamma)
    return result


def checkpoint_context(
    env, *, dataset_id: str, dataset_checksums: Dict[str, str], scenario_id: str,
    hyperparameters: Dict[str, Any], training_seed: int, training_budget: int,
    rng_protocol: str, risk_parameter_hash: str,
) -> Dict[str, Any]:
    return {
        'state_schema_version': 1,
        'dataset_id': dataset_id,
        'dataset_checksums': dict(sorted(dataset_checksums.items())),
        'task_spec': {'task_id': scenario_id, 'entry': env.entry_node, 'target': env.target_node,
                      'goal_mode': env.goal_mode, 'goal_spec': env.goal_spec,
                      'horizon': env.max_steps},
        'entry': env.entry_node,
        'target': env.target_node,
        'goal_mode': env.goal_mode,
        'goal_spec': env.goal_spec,
        'horizon': env.max_steps,
        'reward_hash': env.reward_contract_metadata['fingerprint'],
        'risk_parameter_hash': risk_parameter_hash,
        'risk_profile_id': env.risk_profile['profile_id'],
        'action_model_version': env.action_model_version,
        'environment_semantics_version': env.semantics_version,
        'hyperparameters': hyperparameters,
        'training_seed': training_seed,
        'training_budget': {'episodes': training_budget},
        'rng_protocol': rng_protocol,
        'resume_training_supported': False,
    }


def _write_checkpoint(path: Path, q_table, context: Dict[str, Any]):
    record = encode_model(q_table, context)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    loaded_record = json.loads(path.read_text(encoding='utf-8'))
    loaded = decode_model(loaded_record, context)
    if loaded != q_table:
        raise ValueError('R3 checkpoint Q-table changed during save/load')
    return loaded_record, loaded


def run_r3_analysis(
    env, output_dir: Path, *, dataset_id: str, dataset_checksums: Dict[str, str],
    scenario_id: str, seeds: Iterable[int], episodes: int, alpha: float, gamma: float,
    epsilon_start: float, epsilon_min: float, epsilon_decay: float,
    max_states: int, planner_seconds: float,
    exploration_strategy: str = 'type_balanced',
    reverse_episode_replay: bool = True,
    reverse_replay_passes: int = 1,
) -> Dict[str, Any]:
    """Train independent models, reload them, evaluate frozen policies, and replay traces."""
    output_dir = Path(output_dir)
    security_parameters = env.action_security_manifest()
    if security_parameters['default_action_count']:
        raise ValueError('R3 refuses action catalogs containing DEFAULT security parameters')
    risk_parameter_hash = digest({
        'risk_profile': env.risk_profile,
        'action_parameters': security_parameters,
    })
    hyperparameters = {
        'alpha': alpha, 'gamma': gamma,
        'epsilon_start': epsilon_start, 'epsilon_min': epsilon_min,
        'epsilon_decay': epsilon_decay,
        'exploration': exploration_strategy,
        'exploration_strategy': exploration_strategy,
        'replay_mode': 'reverse_episode' if reverse_episode_replay else 'none',
        'reverse_replay_enabled': reverse_episode_replay,
        'reverse_episode_replay': reverse_episode_replay,
        'reverse_replay_passes': reverse_replay_passes if reverse_episode_replay else 0,
        'state_representation': 'full-v1', 'alpha_schedule': 'fixed',
    }
    rng_protocol = 'split-v1'
    bfs = _planner_result(env, 'bfs', max_states, planner_seconds, gamma)
    dijkstra = _planner_result(env, 'dijkstra', max_states, planner_seconds, gamma)

    EVALUATION_SEED_COUNT = 20
    runs = []
    reward_runs = []
    for seed in seeds:
        started = perf_counter()
        q_table, training = train_q_learning(
            env, [seed], episodes_per_seed=episodes, alpha=alpha, gamma=gamma,
            epsilon_start=epsilon_start, epsilon_min=epsilon_min,
            epsilon_decay=epsilon_decay, rng_protocol=rng_protocol,
            state_representation='full-v1', exploration=exploration_strategy,
            reverse_episode_replay=reverse_episode_replay,
            reverse_replay_passes=reverse_replay_passes,
        )
        training_seconds = perf_counter() - started
        context = checkpoint_context(
            env, dataset_id=dataset_id, dataset_checksums=dataset_checksums,
            scenario_id=scenario_id, hyperparameters=hyperparameters,
            training_seed=seed, training_budget=episodes,
            rng_protocol=rng_protocol, risk_parameter_hash=risk_parameter_hash,
        )
        checkpoint = output_dir / f'security_q_table_seed_{seed}.json'
        model_record, loaded = _write_checkpoint(checkpoint, q_table, context)
        before = copy.deepcopy(loaded)

        # 20 distinct evaluation seeds locked and separated from training seed
        evaluation_seeds = [seed + 1_000_003 + i * 17 for i in range(EVALUATION_SEED_COUNT)]
        started = perf_counter()
        evaluation = evaluate_policy_stochastic(
            env, TrainedQLearningPolicy(loaded, hyperparameters, fallback='lowest_detection'),
            evaluation_seeds, rng_protocol=rng_protocol, gamma=gamma,
        )
        evaluation_seconds = perf_counter() - started
        if loaded != before:
            raise ValueError('Greedy evaluation mutated the loaded Q-table')
        replay_rows = [replay_stochastic_trace(env, trace) for trace in evaluation['traces']]
        replay_verified = bool(replay_rows) and all(row['trace_valid'] for row in replay_rows)
        if not replay_verified:
            raise ValueError('Independent R3 trace replay failed')

        successful_evaluations = sum(evaluation['successes'])
        successful_lengths = [
            length for length, success in zip(evaluation['path_lengths'], evaluation['successes']) if success
        ]
        returns = evaluation['returns']
        return_std = statistics.stdev(returns) if len(returns) > 1 else 0.0
        path_length_std = statistics.stdev(successful_lengths) if len(successful_lengths) > 1 else (0.0 if successful_lengths else None)
        failed_trace_count = len(evaluation_seeds) - successful_evaluations

        # Replay validation of successful policy paths
        successful_records = []
        for eval_seed, trace, path, success, replay_row, episode_return in zip(
            evaluation_seeds, evaluation['traces'], evaluation['paths'], evaluation['successes'],
            replay_rows, evaluation['returns'],
        ):
            # A successful stochastic rollout may contain failed attempts. Replaying
            # only its action IDs through the deterministic base environment can
            # therefore reach the goal early and is not the same experiment. The
            # independent evidence is the full recorded-outcome replay above.
            if success and replay_row['trace_valid'] and replay_row['goal_achieved']:
                effective_path = [
                    step['selected_action'] for step in trace['steps'] if step.get('success') is True
                ]
                deterministic = replay(env.base_env, effective_path)
                if not deterministic['success']:
                    raise ValueError('Successful trace has no replayable successful-action dependency path')
                successful_records.append({
                    'evaluation_seed': eval_seed,
                    'return': episode_return,
                    'path': path,
                    'effective_path': effective_path,
                    'trace': trace,
                })
        successful_replays = len(successful_records)
        replay_passed_paths = [record['path'] for record in successful_records]
        replay_passed_effective_paths = [record['effective_path'] for record in successful_records]

        representative_successful_path = None
        if successful_records:
            successful_records.sort(key=lambda record: (record['return'], record['evaluation_seed']))
            chosen = successful_records[len(successful_records) // 2]
            chosen_path = chosen['path']
            representative_actions = []
            for step in chosen['trace']['steps']:
                aid = step['selected_action']
                evidence_state = SecurityAwareState.from_canonical(step['state_before'])
                representative_actions.append({
                    'action_id': aid,
                    'source': env.actions_dict[aid]['source'],
                    'target': env.actions_dict[aid]['target'],
                    'type': env.actions_dict[aid]['type'],
                    'capability': env.actions_dict[aid].get('capability'),
                    'evidence': _action_evidence(env, aid, evidence_state),
                    'sampled_success': step.get('success'),
                    'sampled_detected': step.get('detected'),
                })
            representative_successful_path = {
                'action_ids': chosen_path,
                'successful_action_ids': chosen['effective_path'],
                'length': len(chosen_path),
                'success': True,
                'replay_passed': True,
                'trace_replay_verified': True,
                'evaluation_seed': chosen['evaluation_seed'],
                'actions': representative_actions,
            }

        training_returns = training['episode_returns']
        training_successes = training['episode_successes']
        run = {
            'seed': seed,
            'training_status': 'completed',
            'configured_episodes': episodes,
            'recorded_episodes': training['total_episodes'],
            'training_interactions': training['training_interactions'],
            'training_success_rate': sum(training_successes) / len(training_successes),
            'training_mean_return': math.fsum(training_returns) / len(training_returns),
            'training_seconds': training_seconds,
            'checkpoint_path': checkpoint.name,
            'checkpoint_checksum': model_record['checksum'],
            'checkpoint_roundtrip_verified': True,
            'evaluation_status': 'found' if successful_evaluations > 0 and successful_replays > 0 else 'inconclusive',
            'evaluation_episode_count': evaluation['episodes_evaluated'],
            'evaluation_seed_count': len(evaluation_seeds),
            'evaluation_seeds': evaluation_seeds,
            'successful_evaluations': successful_evaluations,
            'failed_trace_count': failed_trace_count,
            'replay_passed_count': successful_replays,
            'replay_failed_count': successful_evaluations - successful_replays,
            'replay_passed_paths': replay_passed_paths,
            'replay_passed_effective_paths': replay_passed_effective_paths,
            'evaluation_seconds': evaluation_seconds,
            'success_rate': evaluation['success_rate'],
            'mean_return': evaluation['mean_return'],
            'return_std': return_std,
            'median_return': evaluation['median_return'],
            'mean_path_length': statistics.mean(successful_lengths) if successful_lengths else None,
            'mean_path_length_success_only': statistics.mean(successful_lengths) if successful_lengths else None,
            'path_length_std_success_only': path_length_std,
            'detection_rate': evaluation['detection_rate'],
            'terminal_failure_rate': failed_trace_count / len(evaluation_seeds),
            'mean_detection_count': evaluation['mean_detection_count'],
            'mean_effort': evaluation['mean_effort'],
            'dead_end_rate': evaluation['dead_end_rate'],
            'q_table_hit_rate': evaluation['q_table_hit_rate'],
            'fallback_rate': evaluation['fallback_rate'],
            'trace_replay_verified': replay_verified,
            'representative_successful_path': representative_successful_path,
            'representative_path_length': representative_successful_path['length'] if representative_successful_path else None,
            'representative_seed': (representative_successful_path['evaluation_seed']
                                    if representative_successful_path else None),
            'evaluation_paths': evaluation['paths'],
            'termination_reasons': evaluation['termination_reasons'],
        }
        runs.append(run)
        reward_runs.append({'seed': seed, 'evaluation_seeds': evaluation_seeds,
                            'traces': evaluation['traces'], 'replay': replay_rows})

    with (output_dir / 'benchmark.csv').open('w', encoding='utf-8', newline='') as stream:
        fields = ['seed', 'training_status', 'training_success_rate', 'training_mean_return',
                  'evaluation_status', 'success_rate', 'mean_return', 'mean_path_length',
                  'q_table_hit_rate', 'fallback_rate']
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(runs)

    eligible_runs = [r for r in runs if r.get('representative_successful_path') is not None]
    if eligible_runs:
        eligible_runs.sort(key=lambda r: r['mean_return'])
        selected_run = eligible_runs[len(eligible_runs) // 2]
        rep_selection = {
            'rule': 'median_successful_return',
            'eligible': 'replay_passed_successful_runs',
            'selected_seed': selected_run['seed'],
            'selected_training_seed': selected_run['seed'],
            'selected_evaluation_seed': selected_run['representative_successful_path']['evaluation_seed'],
            'representative_successful_path': selected_run['representative_successful_path'],
            'trace_replay_verified': True,
        }
    else:
        rep_selection = {
            'rule': 'median_successful_return',
            'eligible': 'replay_passed_successful_runs',
            'selected_seed': None,
            'selected_training_seed': None,
            'selected_evaluation_seed': None,
            'representative_successful_path': None,
            'trace_replay_verified': False,
        }

    validated_paths = []
    for run in eligible_runs:
        for candidate_path in run['replay_passed_effective_paths']:
            if candidate_path not in validated_paths:
                validated_paths.append(candidate_path)
    ranking_actions = {
        action_id: {
            **action,
            'id': action.get('id', action_id),
            'capability': action.get('capability', action.get('action_type', action.get('type'))),
        }
        for action_id, action in env.actions_dict.items()
    }
    ranking_env = env.base_env.clone(actions_dict=ranking_actions)
    choke_points = rank_choke_points(ranking_env, validated_paths)
    choke_points['sampling'] = {
        'methods': ['q_learning_replay_validated'],
        'unique_paths_observed': len(validated_paths),
        'truncated': False,
        'scope': 'successful R3 policy paths that passed independent deterministic replay',
        'global_choke_point_claim': False,
    }
    remediations = []
    for candidate in [item for item in choke_points['ranking'] if item.get('remediable')][:3]:
        try:
            sim_graph, sim_actions = remediate(env.G, candidate)
            sim_parameters = {
                action_id: env.get_action_params(action_id)
                for action_id in sim_actions
            }
            sim_env = SecurityAwareEnv(
                sim_graph, sim_actions, env.entry_node, env.target_node, env.max_steps,
                env.goal_mode, goal_spec=env.goal_spec,
                action_security_params=sim_parameters,
                risk_profile_id=env.risk_profile['profile_id'],
                reward_config=env.reward_config,
                semantics_version=env.semantics_version,
            )
            after_bfs = _planner_result(sim_env, 'bfs', max_states, planner_seconds, gamma)
            survived = 0
            for path in validated_paths:
                try:
                    survived += bool(replay(sim_env.base_env, path)['success'])
                except ValueError:
                    pass
            if after_bfs['status'] == 'inconclusive':
                conclusion = 'inconclusive'
            elif after_bfs['status'] == 'found':
                conclusion = 'alternative_found'
            elif bfs['status'] == 'found':
                conclusion = 'blocked_within_horizon'
            else:
                conclusion = 'before_not_confirmed_found'
            if candidate['kind'] == 'permission':
                change = candidate['permission']
            elif candidate['kind'] == 'membership':
                change = {key: candidate['edge'][key] for key in ('source', 'target', 'relation')}
            else:
                action = candidate['action']
                change = action_dependency(action) or {
                    'node': action['target'], 'action_type': action['type'],
                    'properties': ['hasspn', 'serviceprincipalnames'] if action['type'] == 'KERBEROAST' else ['dontreqpreauth'],
                }
            remediations.append({
                'candidate': candidate,
                'candidate_id': candidate['id'],
                'scope': analysis_scope(env.base_env),
                'simulation_only': True,
                'change': change,
                'before_bfs': bfs,
                'after_bfs': after_bfs,
                'conclusion': conclusion,
                'sample_replay': {
                    'total': len(validated_paths),
                    'survived': survived,
                    'invalidated': len(validated_paths) - survived,
                },
                'global_choke_point_claim': False,
            })
        except (KeyError, ValueError) as error:
            remediations.append({
                'candidate': candidate, 'candidate_id': candidate.get('id'),
                'scope': analysis_scope(env.base_env), 'simulation_only': True,
                'status': 'failed',
                'error': {'type': type(error).__name__, 'message': str(error)},
                'global_choke_point_claim': False,
            })

    representative_score = None
    if rep_selection['representative_successful_path']:
        representative_score = _score_expected_path(
            env, rep_selection['representative_successful_path']['successful_action_ids'], gamma
        )
    planner_results = {'bfs': bfs, 'dijkstra': dijkstra}
    planners_comparable = all(
        result.get('status') == 'found'
        and result.get('replay', {}).get('success') is True
        and result.get('score', {}).get('valid') is True
        for result in planner_results.values()
    )
    complete_comparison = planners_comparable and bool(
        representative_score and representative_score.get('valid')
    )
    comparison = {
        'valid': complete_comparison,
        'reason': (
            'Planner paths were replayed and scored under the shared R3 expected-transition contract; optimization objectives remain different.'
            if complete_comparison else
            'At least one method did not produce a found, replay-passed path; no complete cross-method return comparison is claimed.'
        ),
        'shared_contract': {
            'dataset_id': dataset_id,
            'entry': env.entry_node,
            'target': env.target_node,
            'goal_mode': env.goal_mode,
            'goal_spec': env.goal_spec,
            'horizon': env.max_steps,
            'reward_profile': 'R3_SECURITY_AWARE_V1',
            'reward_fingerprint': env.reward_contract_metadata['fingerprint'],
            'transition_semantics': env.semantics_version,
            'action_model_version': env.action_model_version,
            'path_score_mode': 'deterministic expected transition',
            'policy_aggregate_mode': '20 locked stochastic rollouts per training seed',
        },
        'objective_alignment': {
            'aligned': False,
            'bfs': 'minimum action count',
            'dijkstra': 'minimum declared additive effort cost',
            'q_learning': 'maximum expected discounted R3 return',
        },
        'methods': {
            name: {
                'status': result.get('status'),
                'replay_passed': result.get('replay', {}).get('success') if result.get('replay') else None,
                'scored_under_shared_contract': result.get('score', {}).get('valid') if result.get('score') else False,
            }
            for name, result in planner_results.items()
        } | {
            'q_learning': {
                'status': 'found' if eligible_runs else 'inconclusive',
                'replay_passed': bool(eligible_runs),
                'scored_under_shared_contract': bool(
                    representative_score and representative_score.get('valid')
                ),
                'representative_path_score': representative_score,
                'evaluation_mode': '20 locked stochastic rollouts per training seed',
            }
        },
    }
    demo_conditions = {
        'at_least_two_replay_validated_paths': len(validated_paths) >= 2,
        'shortest_path_has_lower_security_aware_return': bool(
            representative_score and bfs.get('score')
            and representative_score['discounted_return'] > bfs['score']['discounted_return']
        ),
        'representative_rl_path_replay_passed': bool(rep_selection['representative_successful_path']),
        'uses_unverified_honeypot_claim': False,
        'task_locked_before_final_evaluation': True,
    }
    demo_eligible = (
        demo_conditions['at_least_two_replay_validated_paths']
        and demo_conditions['shortest_path_has_lower_security_aware_return']
        and demo_conditions['representative_rl_path_replay_passed']
        and not demo_conditions['uses_unverified_honeypot_claim']
    )
    task_role = (
        'smoke_integration'
        if bfs.get('status') == 'found' and bfs.get('path_length') == 1
        else 'locked_demo_candidate' if demo_eligible else 'scoped_analysis'
    )

    return {
        'analysis_schema_version': 3,
        'dataset_id': dataset_id,
        'scenario_id': scenario_id,
        'source_id': env.entry_node,
        'target_id': env.target_node,
        'goal_mode': env.goal_mode,
        'goal_spec': env.goal_spec,
        'max_steps': env.max_steps,
        'state_model': 'SecurityAwareState-v1',
        'action_model_version': env.action_model_version,
        'environment_semantics_version': env.semantics_version,
        'reward_profile': 'R3_SECURITY_AWARE_V1',
        'reward_contract': env.reward_contract_metadata,
        'risk_profile': env.risk_profile,
        'risk_profile_id': env.risk_profile['profile_id'],
        'risk_parameter_fingerprint': risk_parameter_hash,
        'security_parameters': security_parameters,
        'hyperparameters': hyperparameters,
        'rng_protocol': {'training': rng_protocol, 'evaluation': rng_protocol,
                         'evaluation_seed_derivation': 'training_seed + 1000003 + 17*i (i=0..19)'},
        'bfs': bfs,
        'dijkstra': dijkstra,
        'planner_objectives': {
            'bfs': 'minimum action count',
            'dijkstra': 'minimum declared additive cost',
            'q_learning': 'maximum expected R3 return',
        },
        'comparison': comparison,
        'representative_policy_selection': rep_selection,
        'representative_successful_path': rep_selection['representative_successful_path'],
        'representative_path_length': (rep_selection['representative_successful_path']['length']
                                       if rep_selection['representative_successful_path'] else None),
        'representative_seed': rep_selection['selected_evaluation_seed'],
        'representative_training_seed': rep_selection['selected_training_seed'],
        'task_role': task_role,
        'demo_eligibility': {'eligible': demo_eligible, 'conditions': demo_conditions,
                             'selection_policy': 'declared before final evaluation; no post-result task reselection'},
        'security_choke_points': choke_points,
        'remediation': remediations,
        'runs': runs,
        'summary': {
            'independent_model_count': len(runs),
            'successful_greedy_policies': sum(row['evaluation_status'] == 'found' for row in runs),
            'all_checkpoint_roundtrips_verified': all(row['checkpoint_roundtrip_verified'] for row in runs),
            'all_trace_replays_verified': all(row['trace_replay_verified'] for row in runs),
            'evaluation_seed_count_per_model': EVALUATION_SEED_COUNT,
            'overall_success_rate': statistics.mean(r['success_rate'] for r in runs) if runs else None,
            'overall_mean_return': statistics.mean(r['mean_return'] for r in runs) if runs else None,
        },
        'reward_trace': {'reward_contract': env.reward_contract_metadata, 'runs': reward_runs},
        'limitations': LIMITATIONS,
    }
