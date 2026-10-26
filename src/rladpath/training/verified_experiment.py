"""Versioned orchestration of the existing trainer, evaluator and candidate validator."""
import copy
import datetime
import json
import math
import statistics
import time
import uuid
from pathlib import Path

from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.policies.baseline_policies import (
    BFSHopPolicy, DijkstraEffortPolicy, DijkstraRiskStaticPolicy, RandomLegalPolicy,
    LowestDetectionPolicy, TrainedQLearningPolicy, EstimatingReplanningPlannerPolicy,
    evaluate_policy_stochastic, replay_stochastic_trace,
)
from rladpath.training.q_trainer import train_q_learning
from rladpath.training.security_model import encode_model, decode_model, digest
from rladpath.training.reward_specification import specification
from rladpath.paths import source_fingerprint
from rladpath.display import truncate4
from rladpath.review2 import evaluate_candidates
from rladpath.planning import plan
from rladpath.actions.action_model import build_action_candidates
from rladpath.choke_point_benchmarks import evaluate_choke_point_methods


def canonical_benchmark():
    """Versioned synthetic variant using production permissions/action IDs for remediation."""
    graph, historical, parameters, meta = create_security_aware_benchmark_graph()
    # This benchmark studies control paths, not ticket acquisition. The historical
    # generator remains unchanged for the 93.0 regression.
    for _, attributes in graph.nodes(data=True):
        attributes.pop('hasspn', None)
        attributes.pop('serviceprincipalnames', None)
    for _, _, _, attributes in graph.edges(keys=True, data=True):
        attributes['relation'] = 'ACLCapability'
        attributes['rights'] = attributes['action_type']
    actions = build_action_candidates(graph)
    lookup = {(a['source'],a['target'],a['action_type']):parameters[key] for key,a in historical.items()}
    params = {key:lookup[(a['source'],a['target'],a['capability'])] for key,a in actions.items()}
    meta = {**meta,'variant':'canonical-control-permissions-v1','historical_fixture_unchanged':True}
    return graph, actions, params, meta


def run_verified(root):
    root = Path(root)
    start = time.perf_counter()
    run_id = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    out = root / 'outputs/research_verified' / run_id
    for name in ('protocol','reward','provenance','models','training','evaluations','replay','ablation','baselines','choke_points','timing','statistics','report'):
        (out/name).mkdir(parents=True, exist_ok=False)

    def save(path, value):
        (out/path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')

    protocol = {'version':'verified-static-v2', 'run_id':run_id, 'source_type':'synthetic_benchmark',
        'scope':'known-model static benchmark regression and Q/fallback attribution; no general MDP or operational superiority claim',
        'primary_metric':'undiscounted base return', 'secondary_metric':'single-pair reachability after one permission intervention',
        'training_seeds':[3101,3102,3103], 'dev_seeds':list(range(4100,4120)),
        'final_seeds':list(range(6100,6130)), 'previous_iteration_seeds_5100_5129':'now development; canonical-schema repair and decision-key ablation', 'historical_seeds_200_229':'regression/dev only',
        'grid':[{'alpha':.1,'gamma':.9,'alpha_schedule':'fixed','epsilon_decay':.99},
                {'alpha':.1,'gamma':1.,'alpha_schedule':'fixed','epsilon_decay':.99},
                {'alpha':.5,'gamma':1.,'alpha_schedule':'visit','epsilon_decay':.99},
                {'alpha':.1,'gamma':1.,'alpha_schedule':'fixed','epsilon_decay':.99,'state_representation':'decision-v1'},
                {'alpha':.5,'gamma':1.,'alpha_schedule':'visit','epsilon_decay':.995,'state_representation':'decision-v1'}],
        'episodes_per_model':500, 'rng_protocol':'split-v1', 'crn_claim':False,
        'sensitivity':{'weights':['goal','step','effort_weight','detection_weight','failure_penalty','dead_end_penalty','budget_exhaustion_penalty'],
            'multipliers':[.5,2.], 'evaluation':'dev only; evaluated with unchanged base reward; not used to select a winning reward scale'},
        'tie_tolerance':1e-9, 'candidate_k':3, 'candidate_budget_meaning':'ranking_comparison: cumulative top-k source revocations on a fresh clone per method',
        'individual_validation_budget_meaning':'validation.json interventions remain separate single-permission diagnostics',
        'choke_benchmark_schema_version':2, 'choke_intervention_mode':'cumulative_top_k',
        'planner_candidate_ranking':'single-path BFS and single-path unit-action-v1 Dijkstra',
        'selection_rule':'highest mean dev base return across three independent training runs; first grid candidate on ties',
        'ci_method':'95% t interval across three independent model means; conditional on one fixed topology and shared evaluation seed set',
        'limitations':['One historical topology; not final evidence across graph families.',
            'Security MDP v3 preserves numeric precision; historical v2 regression remains separately versioned.',
            'Known-model planners optimize declared static objectives, not expected MDP return.',
            'Interaction-estimating replanning baseline included for learning-from-interaction setting.',
            'No evidence of empirically calibrated detection or success probabilities.']}
    save('protocol/locked.json', protocol)  # Before any evaluation/training.
    save('provenance/implementation.json', source_fingerprint())
    graph, actions, params, meta = canonical_benchmark()
    env = SecurityAwareEnv(graph, actions, meta['entry_node'], meta['target_node'], max_steps=6, action_security_params=params, semantics_version='security-mdp-v3')
    benchmark = {'metadata':meta,'actions':actions,'parameters':{key:value.to_dict() for key,value in params.items()},
                 'nodes':list(graph.nodes(data=True)), 'edges':list(graph.edges(keys=True,data=True))}
    save('provenance/benchmark.json', benchmark)
    benchmark_hash = digest(benchmark)
    save('reward/specification.json', specification(env,.9))
    candidates, tuning_seconds = [], 0.
    for index, config in enumerate(protocol['grid']):
        means = []
        for seed in protocol['training_seeds']:
            tick = time.perf_counter()
            table, training = train_q_learning(env, [seed], episodes_per_seed=protocol['episodes_per_model'], rng_protocol='split-v1', **config)
            training_time = time.perf_counter()-tick
            context = {'task_spec':{'entry':env.entry_node,'target':env.target_node,'goal':env.goal_mode,'horizon':env.max_steps},
                'dataset_or_benchmark_hash':benchmark_hash, 'reward_hash':env.reward_contract_metadata['fingerprint'],
                'risk_profile_hash':digest(benchmark['parameters']), 'action_model_version':'a3-capabilities-v2', 'environment_semantics_version':env.semantics_version,
                'hyperparameters':config,'training_seed':seed,'training_budget':protocol['episodes_per_model'],'rng_protocol':'split-v1'}
            model_id = f'candidate_{index}_seed_{seed}'
            model = encode_model(table, context)
            save(f'models/{model_id}.json', model)
            save(f'training/{model_id}.json', {**training,'training_seconds':training_time})
            tick = time.perf_counter()
            loaded = decode_model(json.loads((out/f'models/{model_id}.json').read_text(encoding='utf-8')), context)
            load_seconds = time.perf_counter()-tick
            assert loaded == table
            dev = evaluate_policy_stochastic(env, TrainedQLearningPolicy(loaded, config, fallback='random'), protocol['dev_seeds'], rng_protocol='split-v1', gamma=config['gamma'])
            means.append(dev['mean_return'])
            save(f'evaluations/dev_{model_id}.json',dev)
            tuning_seconds += training_time + load_seconds + sum(dev['episode_seconds'])
        candidates.append({'index':index,'model_means':means,'mean':statistics.mean(means)})
    winner = max(candidates,key=lambda row:row['mean'])['index']
    save('protocol/selected.json',{'selected_candidate':winner,'dev_results':candidates,'tuning_seconds':tuning_seconds})
    config = protocol['grid'][winner]
    save('reward/selected_specification.json',specification(env,config['gamma']))
    sensitivity_rows = []
    for weight in protocol['sensitivity']['weights']:
        for multiplier in protocol['sensitivity']['multipliers']:
            reward = {**env.reward_config, weight: env.reward_config[weight]*multiplier}
            variant = SecurityAwareEnv(graph,actions,env.entry_node,env.target_node,max_steps=6,
                action_security_params=params,reward_config=reward,semantics_version=env.semantics_version)
            for seed in protocol['training_seeds']:
                tick = time.perf_counter()
                table, trace = train_q_learning(variant,[seed],episodes_per_seed=protocol['episodes_per_model'],rng_protocol='split-v1',**config)
                seconds = time.perf_counter()-tick
                model_id = f'sensitivity_{weight}_{multiplier}_seed_{seed}'
                context = {'task_spec':{'entry':env.entry_node,'target':env.target_node,'horizon':env.max_steps,'goal':env.goal_mode},
                    'dataset_or_benchmark_hash':benchmark_hash,'reward_hash':variant.reward_contract_metadata['fingerprint'],
                    'risk_profile_hash':digest(benchmark['parameters']),'environment_semantics_version':env.semantics_version,
                    'state_representation':config.get('state_representation','full-v1'),
                    'hyperparameters':config,'training_seed':seed,'training_budget':protocol['episodes_per_model']}
                saved = encode_model(table,context)
                save(f'models/{model_id}.json',saved)
                save(f'training/{model_id}.json',trace)
                loaded = decode_model(json.loads((out/f'models/{model_id}.json').read_text(encoding='utf-8')),context)
                result = evaluate_policy_stochastic(env,TrainedQLearningPolicy(loaded,config,fallback='random'),protocol['dev_seeds'],rng_protocol='split-v1',gamma=config['gamma'])
                save(f'evaluations/{model_id}.json',result)
                sensitivity_rows.append({'component':weight,'multiplier':multiplier,'training_seed':seed,
                    'training_reward_hash':variant.reward_contract_metadata['fingerprint'],'base_evaluation_reward_hash':env.reward_contract_metadata['fingerprint'],
                    'base_mean_return':result['mean_return'],'success_rate':result['success_rate'],'training_seconds':seconds})
    save('reward/sensitivity.json',sensitivity_rows)
    results, replay_results, interventions = [], [], []
    for seed in protocol['training_seeds']:
        model_id = f'candidate_{winner}_seed_{seed}'
        record = json.loads((out/f'models/{model_id}.json').read_text(encoding='utf-8'))
        loaded = decode_model(record,record['context'])
        before = copy.deepcopy(loaded)
        policies = [('random',RandomLegalPolicy()),('lowest_detection',LowestDetectionPolicy()),
            ('empty_random',TrainedQLearningPolicy({},fallback='random')),
            ('empty_lowest_detection',TrainedQLearningPolicy({},fallback='lowest_detection')),
            ('trained_random',TrainedQLearningPolicy(loaded,config,fallback='random')),
            ('trained_lowest_detection',TrainedQLearningPolicy(loaded,config,fallback='lowest_detection')),
            ('bfs',BFSHopPolicy()),('dijkstra_effort',DijkstraEffortPolicy()),('dijkstra_risk',DijkstraRiskStaticPolicy())]
        estimating = EstimatingReplanningPlannerPolicy()
        estimating.fit_from_interactions(env,[seed],episodes_per_seed=protocol['episodes_per_model'],rng_protocol='split-v1')
        policies.append(('estimating_replanner',estimating))
        for name, policy in policies:
            result = evaluate_policy_stochastic(env,policy,protocol['final_seeds'],rng_protocol='split-v1',gamma=config['gamma'])
            result.update(method=name,model_id=model_id,training_seed=seed,run_id=run_id)
            save(f'evaluations/{model_id}_{name}.json',result)
            results.append(result)
            replay_rows = [replay_stochastic_trace(env,trace) for trace in result['traces']]
            if not all(row['trace_valid'] for row in replay_rows):
                raise ValueError('Replay validation failed; current index not published')
            replay_results.append({'model_id':model_id,'method':name,'episodes':replay_rows})
            paths = [[step['selected_action'] for step in trace['steps'] if step['success']] for trace in result['traces'] if trace['goal_achieved']]
            tick = time.perf_counter()
            rows = evaluate_candidates(env.base_env,paths,limit=protocol['candidate_k'],max_states=5000,max_seconds=2)
            interventions.append({'model_id':model_id,'method':name,'candidates':rows,'seconds':time.perf_counter()-tick})
        assert loaded == before, 'Evaluation mutated model'
    save('replay/validation.json',replay_results)
    trained_paths = [[step['selected_action'] for step in trace['steps'] if step['success']]
                     for r in results if r['method'] == 'trained_random'
                     for trace in r['traces'] if trace['goal_achieved']]
    choke_ranking_comp = evaluate_choke_point_methods(env, trained_paths, k=protocol['candidate_k'], seed=protocol['training_seeds'][0])
    save('choke_points/ranking_comparison.json', choke_ranking_comp)
    save('choke_points/validation.json',{'before':plan(env.base_env,max_states=5000,max_seconds=2),
                                        'interventions':interventions,
                                        'ranking_comparison':choke_ranking_comp})
    rows=[]
    for name in sorted({row['method'] for row in results}):
        samples=[row for row in results if row['method']==name]
        values=[row['mean_return'] for row in samples]
        mean=statistics.mean(values)
        sd=statistics.stdev(values) if len(values)>1 else 0.0
        margin=4.302652729911275*sd/math.sqrt(len(values)) if len(values)>1 else 0.0
        rows.append({'method':name,'model_count':len(values) if name.startswith('trained_') or name=='estimating_replanner' else 0,'evaluation_seed_count':len(protocol['final_seeds']),'mean_return':mean,'model_mean_sd':sd,
            'ci95_model_means':[mean-margin,mean+margin] if name.startswith('trained_') or name=='estimating_replanner' else None, 'success_rate':statistics.mean(row['success_rate'] for row in samples),
            'fallback_rate':statistics.mean(row['fallback_rate'] for row in samples),
            'q_table_hit_rate':statistics.mean(row['q_table_hit_rate'] for row in samples)})
    by_name={row['method']:row for row in rows}
    delta=by_name['trained_random']['mean_return']-by_name['empty_random']['mean_return']
    planner_delta=by_name['trained_random']['mean_return']-by_name['dijkstra_risk']['mean_return']
    conclusion={'technical_validation':'model_roundtrip_and_replay_passed',
        'research_hypothesis_result':'not_established_across_tasks',
        'operational_evidence_status':'synthetic_only_not_lab_calibrated',
        'trained_minus_empty_same_random_fallback':delta,
        'trained_minus_dijkstra_risk':planner_delta,
        'relation_to_dijkstra_risk':'tie' if abs(planner_delta)<=protocol['tie_tolerance'] else 'win' if planner_delta>0 else 'loss',
        'security_improvement_claim':False, 'limitations':protocol['limitations']}
    summary={'run_id':run_id,'dataset_id':'synthetic_security_aware_multi_branch','task_id':'S_ENTRY_T_TARGET_h6',
        'model_ids':[f'candidate_{winner}_seed_{seed}' for seed in protocol['training_seeds']],
        'reward_version':env.reward_contract_metadata['version'],'source_type':'synthetic_benchmark',
        'result_status':'validated_scoped_experiment','metrics':rows,'conclusion':conclusion,
        'choke_point_comparison':choke_ranking_comp,
        'reward_components':specification(env,config['gamma'])['components']}
    save('statistics/summary.json',summary)
    save('ablation/summary.json',rows)
    save('baselines/objectives.json',{'bfs':'minimum successful-transition hops','dijkstra_effort':'declared effort',
        'dijkstra_risk':'effort + declared expected alert increments','known_model':True,
        'estimating_replanner':'dijkstra replanning on transition probabilities and costs estimated from interaction',
        'caching':'no cache for any policy; full episode timings recorded; no speed superiority claim'})
    save('timing/summary.json',{'tuning_seconds':tuning_seconds,'end_to_end_seconds':time.perf_counter()-start,'mode':'cold per model, no planner cache'})
    lines=['# Verified synthetic experiment', '', f'Run: {run_id}', '', '| Method | Mean base return | Q hit | Fallback |', '|---|---:|---:|---:|']
    lines.extend(f"| {r['method']} | {truncate4(r['mean_return'])} | {truncate4(r['q_table_hit_rate'])} | {truncate4(r['fallback_rate'])} |" for r in rows)
    lines += ['',f"Trained minus empty (random fallback): {truncate4(delta)}.",f"Trained minus Dijkstra-risk: {truncate4(planner_delta)} ({conclusion['relation_to_dijkstra_risk']}).",'',
        '## Choke-point ranking comparison (budget k=3)', '',
        '| Ranking method | Candidates applied | Reachable after | Reduction | Analysis time (s) |',
        '|---|---:|---:|---:|---:|']
    for m_name, m_data in choke_ranking_comp['methods'].items():
        lines.append(f"| {m_name} | {m_data['candidates_applied']} | {m_data['reachable_after']} | {truncate4(m_data['reachability_reduction'])} | {m_data['analysis_time_display']} |")
    lines += ['', 'Technical validation passed. Research superiority across tasks is not established. Operational evidence is synthetic only.', '', *protocol['limitations']]
    (out/'report/report.md').write_text('\n'.join(lines),encoding='utf-8')
    manifest={str(p.relative_to(out)).replace('\\','/'):digest(json.loads(p.read_text(encoding='utf-8'))) for p in out.rglob('*.json')}
    save('provenance/artifact_validation.json',{'validated':True,'json_checksums':manifest})
    index={'run_id':run_id,'summary':'statistics/summary.json','summary_checksum':digest(summary),'validated':True}
    temporary=out.parent/'current.tmp'
    temporary.write_text(json.dumps(index,indent=2),encoding='utf-8')
    temporary.replace(out.parent/'current.json')
    return out
