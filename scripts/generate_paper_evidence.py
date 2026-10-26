"""Generate Checkpoint C learning curves and a reproducible paper evidence package."""
from __future__ import annotations

import argparse, copy, json, statistics, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from rladpath.benchmark.multi_path_benchmark import create_multi_path_env
from rladpath.evaluation.evaluation_seeds import DEV_SEEDS, LOCKED_TRAINING_SEEDS_20, generate_evaluation_seeds, seed_set_fingerprint, validate_training_seeds
from rladpath.evaluation.fair_evaluator import evaluate_policy_fair
from rladpath.evaluation.paper_evidence import aggregate, convergence_rows, figures_from_aggregates, full_convergence_gate, learned_action_rate, rows_from_metrics, sha256_file, source_fingerprint, write_csv, write_json
from rladpath.evaluation.statistical_tests import hierarchical_bootstrap_ci95, compute_training_seed_stability
from rladpath.policies.baseline_policies import BFSHopPolicy, DijkstraRiskStaticPolicy, TrainedQLearningPolicy
from rladpath.training.q_trainer import train_q_learning
from rladpath.training.security_model import decode_model, digest, encode_model

CHECKPOINTS=[0,25,50,100,200,400,600,800,1000,1200]
METHODS=('q_learning','bfs','dijkstra')
FIELDS=['benchmark_id','training_seed','checkpoint_episode','evaluation_seed','method','return','success','detection','effort','execution_steps','replay_valid','q_table_size','training_seconds','learned_action_count','fallback_action_count']
HYPER={'alpha':.1,'gamma':1.0,'epsilon_start':1.0,'epsilon_min':.05,'epsilon_decay':.995,
       'exploration':'type_balanced','reverse_episode_replay':True,'reverse_replay_passes':2,
       'rng_protocol':'split-v1','state_representation':'full-v1','alpha_schedule':'fixed'}

def eval_policy(env, policy, seeds):
    return evaluate_policy_fair(env,policy,seeds,rng_protocol='action-indexed-v1',gamma=HYPER['gamma'])

def equal_eval(a,b):
    keys=('returns','successes','paths','path_lengths','replay_validity')
    return all(a[k]==b[k] for k in keys)

def decisive_sources():
    return [ROOT/p for p in ('src/rladpath/agents/qlearning.py','src/rladpath/training/q_trainer.py',
      'src/rladpath/policies/baseline_policies.py','src/rladpath/env/security_aware_env.py','src/rladpath/rewards.py',
      'src/rladpath/risk_profiles.py','src/rladpath/benchmark/multi_path_benchmark.py','src/rladpath/evaluation/fair_evaluator.py',
      'src/rladpath/evaluation/statistical_tests.py','src/rladpath/evaluation/paper_evidence.py','scripts/generate_paper_evidence.py')]

def model_context(meta, seed, cp, reward_fp):
    return {'dataset_id':meta['benchmark_id'],'scenario_id':'checkpoint-c-learning-curve','action_model_version':'a3-capabilities-v2',
            'reward_profile':'R3_SECURITY_AWARE_V1','reward_fingerprint':reward_fp,'state_schema':'security-q-v1/full-v1',
            'training_seed':seed,'checkpoint_episode':cp,'hyperparameters':HYPER}

def run_learning(out, training_seeds, eval_seeds):
    env,meta=create_multi_path_env(max_steps=8); reward_fp=digest(env.reward_config); all_rows=[]
    baselines={'bfs':eval_policy(env,BFSHopPolicy(allow_fallback=False),eval_seeds),
               'dijkstra':eval_policy(env,DijkstraRiskStaticPolicy(allow_fallback=False),eval_seeds)}
    for cp in CHECKPOINTS:
        for method,metrics in baselines.items():
            all_rows.extend(rows_from_metrics(meta['benchmark_id'],None,cp,method,metrics,None,0.0))
    for seed in training_seeds:
        def observer(cp,q_snapshot,info):
            before=copy.deepcopy(q_snapshot); ctx=model_context(meta,seed,cp,reward_fp)
            record=encode_model(q_snapshot,ctx); loaded=decode_model(json.loads(json.dumps(record)),ctx)
            policy=TrainedQLearningPolicy(q_snapshot,{'state_representation':'full-v1'},fallback='random')
            in_memory=eval_policy(env,policy,eval_seeds)
            loaded_eval=eval_policy(env,TrainedQLearningPolicy(loaded,{'state_representation':'full-v1'},fallback='random'),eval_seeds)
            if q_snapshot!=before: raise RuntimeError('Checkpoint evaluation mutated Q-table')
            if not equal_eval(in_memory,loaded_eval): raise RuntimeError('Save/load evaluation differs from in-memory evaluation')
            model_path=out/'models'/f'seed_{seed}'/f'checkpoint_{cp}.json'; write_json(model_path,record)
            all_rows.extend(rows_from_metrics(meta['benchmark_id'],seed,cp,'q_learning',in_memory,len(q_snapshot),info['training_seconds']))
        train_q_learning(env,seeds=[seed],episodes_per_seed=1200,checkpoint_episodes=CHECKPOINTS,checkpoint_observer=observer,**HYPER)
        print(f'learning seed {seed} complete',flush=True)
    return env,meta,reward_fp,all_rows

def sensitivity(out, eval_seeds):
    base_env,_=create_multi_path_env(max_steps=8); base=dict(base_env.reward_config)
    configs=[('r3_standard',{}),('detection_2',{'detection_weight':2}),('detection_6',{'detection_weight':6}),
             ('step_minus_0_5',{'step':-.5}),('step_minus_2',{'step':-2}),('goal_50',{'goal':50}),('goal_200',{'goal':200})]
    rows=[]
    for name,updates in configs:
        cfg={**base,**updates}; env,_=create_multi_path_env(max_steps=8,reward_config=cfg)
        for seed in DEV_SEEDS:
            q,_=train_q_learning(env,seeds=[seed],episodes_per_seed=1200,**HYPER)
            metrics=eval_policy(env,TrainedQLearningPolicy(q,{'state_representation':'full-v1'},fallback='random'),eval_seeds)
            paths=['>'.join(p) for p,s in zip(metrics['paths'],metrics['successes']) if s]
            rows.append({'configuration':name,'development_seed':seed,'reward_fingerprint':digest(env.reward_config),
                         'mean_return':metrics['sampled_mean_return'],'success_rate':metrics['success_rate'],
                         'mean_detection':statistics.mean(sum(bool(x.get('detected')) for x in t['steps']) for t in metrics['traces']),
                         'mean_steps':metrics['mean_path_length'],'replay_validity':metrics['replay_validity'],
                         'policy_signature':max(set(paths),key=paths.count) if paths else None})
        print(f'sensitivity {name} complete',flush=True)
    write_csv(out/'raw/reward_sensitivity.csv',rows); write_json(out/'raw/reward_sensitivity.json',rows)
    return rows

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',type=Path,default=Path('outputs/paper_evidence')); p.add_argument('--run-id'); p.add_argument('--skip-sensitivity',action='store_true'); args=p.parse_args(argv)
    run_id=args.run_id or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out=(ROOT/args.output_dir/run_id).resolve() if not args.output_dir.is_absolute() else (args.output_dir/run_id)
    if out.exists(): raise SystemExit(f'Refusing to overwrite {out}')
    out.mkdir(parents=True); eval_seeds=generate_evaluation_seeds(30); training_seeds=list(LOCKED_TRAINING_SEEDS_20)
    validate_training_seeds(training_seeds,eval_seeds,min_count=20)
    env,meta,reward_fp,rows=run_learning(out,training_seeds,eval_seeds)
    if len([r for r in rows if r['method']=='q_learning'])!=6000: raise RuntimeError('Expected exactly 6000 Q-learning evaluations')
    if any(len([r for r in rows if r['method']==m])!=300 for m in ('bfs','dijkstra')): raise RuntimeError('Expected 30 unique baseline evaluations at each of 10 checkpoints')
    write_csv(out/'raw/learning_curve_data.csv',rows,FIELDS); write_json(out/'raw/learning_curve_data.json',rows)
    aggs=aggregate(rows); final_cp=max(CHECKPOINTS); final_agg=[r for r in aggs if r['checkpoint_episode']==final_cp]
    q_final=[r for r in rows if r['method']=='q_learning' and r['checkpoint_episode']==final_cp]
    final_seed_rows=[]
    for method in ('q_learning',):
        for seed in training_seeds:
            g=[r for r in rows if r['method']==method and r['checkpoint_episode']==final_cp and r['training_seed']==seed]
            final_seed_rows.append({'method':method,'training_seed':seed,'return':statistics.mean(float(r['return']) for r in g),
              'success_rate':statistics.mean(bool(r['success']) for r in g),'replay_validity':statistics.mean(bool(r['replay_valid']) for r in g),
              'mean_detection':statistics.mean(float(r['detection']) for r in g),'mean_effort':statistics.mean(float(r['effort']) for r in g),'mean_steps':statistics.mean(float(r['execution_steps']) for r in g)})
    for method in ('bfs','dijkstra'):
        g=[r for r in rows if r['method']==method and r['checkpoint_episode']==final_cp]
        final_seed_rows.append({'method':method,'training_seed':None,'return':statistics.mean(float(r['return']) for r in g),
          'success_rate':statistics.mean(bool(r['success']) for r in g),'replay_validity':statistics.mean(bool(r['replay_valid']) for r in g),
          'mean_detection':statistics.mean(float(r['detection']) for r in g),'mean_effort':statistics.mean(float(r['effort']) for r in g),'mean_steps':statistics.mean(float(r['execution_steps']) for r in g)})
    write_csv(out/'raw/final_comparison.csv',final_seed_rows)
    paired=[]
    for r in q_final:
        key=(r['training_seed'],r['evaluation_seed']); bfs=next(x for x in rows if x['method']=='bfs' and x['checkpoint_episode']==final_cp and x['evaluation_seed']==r['evaluation_seed']); dij=next(x for x in rows if x['method']=='dijkstra' and x['checkpoint_episode']==final_cp and x['evaluation_seed']==r['evaluation_seed'])
        paired.append({'training_seed':key[0],'evaluation_seed':key[1],'ql_return':r['return'],'bfs_return':bfs['return'],'dijkstra_return':dij['return'],'ql_minus_bfs':float(r['return'])-float(bfs['return']),'ql_minus_dijkstra':float(r['return'])-float(dij['return'])})
    write_csv(out/'raw/paired_differences.csv',paired)
    q_matrix={s:[float(r['return']) for r in q_final if r['training_seed']==s] for s in training_seeds}
    baseline={m:[float(r['return']) for r in rows if r['method']==m and r['checkpoint_episode']==final_cp] for m in ('bfs','dijkstra')}
    stats=[]
    for m in ('bfs','dijkstra'):
        h=hierarchical_bootstrap_ci95(q_matrix,baseline[m],n_bootstrap=10000,seed=4200); stable=compute_training_seed_stability(q_matrix,{m:baseline[m]})['vs_baselines'][m]
        stats.append({'comparison':f'q_learning_minus_{m}',**h,'wins':stable['wins'],'ties':stable['ties'],'losses':stable['losses']})
    conv=convergence_rows(aggs,CHECKPOINTS)
    for c in conv:
        per_seed=[]
        for s in training_seeds:
            g=[r for r in rows if r['method']=='q_learning' and r['training_seed']==s and r['checkpoint_episode']==c['checkpoint_episode']]; per_seed.append(sum(bool(x['success']) for x in g)/len(g)>=.9)
        cp=c['checkpoint_episode']; cp_rows=[r for r in rows if r['method']=='q_learning' and r['checkpoint_episode']==cp]
        cp_matrix={s:[float(r['return']) for r in cp_rows if r['training_seed']==s] for s in training_seeds}
        c['successful_training_seed_rate']=sum(per_seed)/len(per_seed); c['learned_action_rate']=learned_action_rate(cp_rows)
        c['bfs_mean_return']=statistics.mean(baseline['bfs']); c['dijkstra_mean_return']=statistics.mean(baseline['dijkstra'])
        c['ci95_vs_bfs_lower']=hierarchical_bootstrap_ci95(cp_matrix,baseline['bfs'],n_bootstrap=10000,seed=4200)['ci95_lower']
        c['ci95_vs_dijkstra_lower']=hierarchical_bootstrap_ci95(cp_matrix,baseline['dijkstra'],n_bootstrap=10000,seed=4200)['ci95_lower']
        c['convergence_gate_met']=full_convergence_gate(c)
    write_csv(out/'tables/algorithm_comparison.csv',final_agg); write_csv(out/'tables/convergence_summary.csv',conv); write_csv(out/'tables/statistical_tests.csv',stats)
    first=lambda pred: next((c['checkpoint_episode'] for c in conv if pred(c)),None)
    bfs_mean=next(r['mean_return'] for r in final_agg if r['method']=='bfs'); dij_mean=next(r['mean_return'] for r in final_agg if r['method']=='dijkstra')
    summary={'first_checkpoint_with_learned_advantage_over_bfs':first(lambda c:c['checkpoint_episode']>0 and c['learned_action_rate']>=.95 and c['mean_return']>bfs_mean and c['ci95_vs_bfs_lower']>0),'first_checkpoint_with_learned_advantage_over_dijkstra':first(lambda c:c['checkpoint_episode']>0 and c['learned_action_rate']>=.95 and c['mean_return']>dij_mean and c['ci95_vs_dijkstra_lower']>0),'first_checkpoint_meeting_full_convergence_gate':first(lambda c:c['convergence_gate_met']),'checkpoint_zero_policy_source':'untrained_q_table/random_legal_fallback','convergence_status':'converged' if first(lambda c:c['convergence_gate_met']) is not None else 'not_converged_within_budget','final_seed_success_rate':conv[-1]['successful_training_seed_rate'],'final_learned_action_rate':conv[-1]['learned_action_rate']}
    sensitivity_rows=[] if args.skip_sensitivity else sensitivity(out,eval_seeds)
    figure_sources=figures_from_aggregates(out/'figures',aggs,final_seed_rows,paired,stats,summary['first_checkpoint_meeting_full_convergence_gate'])
    write_json(out/'summary.json',summary)
    progression='\n'.join(f"| {c['checkpoint_episode']} | {c['mean_return']:.4f} | {c['success_rate']:.4f} | {c['learned_action_rate']:.4f} | {str(c['convergence_gate_met']).lower()} |" for c in conv)
    comparison='\n'.join(f"| {r['method']} | {r['mean_return']:.4f} | [{r['ci95_lower']:.4f}, {r['ci95_upper']:.4f}] | {r['success_rate']:.4f} | {r['replay_validity']:.4f} |" for r in final_agg)
    stat_text='\n'.join(f"| {r['comparison']} | {r['observed_mean_diff']:.4f} | [{r['ci95_lower']:.4f}, {r['ci95_upper']:.4f}] | {r['wins']}/{r['ties']}/{r['losses']} |" for r in stats)
    sensitivity_text='\n'.join(f"| {name} | {statistics.mean(float(r['success_rate']) for r in sensitivity_rows if r['configuration']==name):.4f} | {statistics.mean(float(r['replay_validity']) for r in sensitivity_rows if r['configuration']==name):.4f} | {statistics.mean(float(r['mean_detection']) for r in sensitivity_rows if r['configuration']==name):.4f} | {statistics.mean(float(r['mean_steps']) for r in sensitivity_rows if r['configuration']==name):.4f} | {', '.join(sorted({str(r['policy_signature']) for r in sensitivity_rows if r['configuration']==name}))} |" for name in sorted({r['configuration'] for r in sensitivity_rows})) if sensitivity_rows else 'Sensitivity skipped by explicit CLI option.'
    report=f"""# Checkpoint C learning and paper evidence

## Protocol

Run `{run_id}` uses 20 locked training seeds, 30 locked evaluation seeds, checkpoints {CHECKPOINTS}, greedy evaluation, action-indexed common random numbers, and independent full-trace replay. Checkpoint C is a controlled synthetic MDP; A3 remains empirical SharpHound integration/semantic evidence and ADSynth remains scale/holdout evidence.

## MDP and reward status

The reward is a **Designed ordinal security-aware reward**: goal +100, step -1, failure -5, dead end -10, budget -20, action-profile effort, and modeled detection weight 4. Windows events corroborate auditability only; they do not calibrate detection probability. BFS minimizes hops, static-risk Dijkstra minimizes its declared additive cost, and Q-learning maximizes expected designed reward.

## Learning progression

| Episode | Mean return | Success | Learned-action rate | Full convergence gate |
|---:|---:|---:|---:|---|
{progression}

Checkpoint 0 is an empty Q-table evaluated with **random legal fallback**, the same neutral fallback used for unseen states at every checkpoint. `lowest_detection` is excluded from the primary learning curve and remains an internal heuristic diagnostic. Checkpoint 0 cannot establish learned advantage.

## Final comparison

| Method | Mean return | CI95 | Success | Replay |
|---|---:|---:|---:|---:|
{comparison}

Baseline confidence intervals bootstrap the 30 unique evaluation-seed outcomes. Q-learning confidence intervals use the training-seed/evaluation-seed hierarchy; repeated baseline values are not treated as independent models.

## Paired statistical results

| Comparison | Mean difference | Hierarchical CI95 | Win/tie/loss by training seed |
|---|---:|---:|---:|
{stat_text}

## Convergence

Status: `{summary['convergence_status']}`. First full-gate checkpoint: `{summary['first_checkpoint_meeting_full_convergence_gate']}`. Final learned-action rate: `{summary['final_learned_action_rate']:.4f}`. The gate requires success, replay, seed coverage, learned-action coverage, moving-return stability, advantage over both baselines, and positive paired CI95 lower bounds.

## Reward sensitivity on development seeds

| Configuration | Success | Replay | Modeled detection | Execution steps | Policy signatures |
|---|---:|---:|---:|---:|---|
{sensitivity_text}

Raw returns are not directly comparable when goal reward or step scale changes. Sensitivity is interpreted through success, replay, detection, execution steps, and policy signature. No sensitivity configuration replaces the locked central reward.

## Claims and threats to validity

Allowed claim: **On the locked synthetic Checkpoint C benchmark, trained Q-learning achieved higher expected designed reward than BFS and static-risk Dijkstra.**

Not allowed: Q-learning is universally superior; this result represents enterprise AD; A3 proves RL superiority. Threats include one designed topology, ordinal uncalibrated parameters, finite seed/budget coverage, fallback use at unseen states, and objectives that differ across algorithms. PNG was not generated because installed tooling has no raster dependency; SVG is the publication artifact.
"""
    (out/'paper_evidence_report.md').write_text(report,encoding='utf-8')
    reproduce=f"python scripts/generate_paper_evidence.py --output-dir outputs/paper_evidence --run-id reproduced_{run_id}\n"
    (out/'reproduce.ps1').write_text(reproduce,encoding='utf-8')
    artifacts=[p for p in out.rglob('*') if p.is_file() and p.name!='figure_manifest.json']
    manifest={'schema_version':'paper-evidence-manifest-v2','run_id':run_id,'benchmark_id':meta['benchmark_id'],'source_sha256':source_fingerprint(decisive_sources(),ROOT),'source_files':[str(p.relative_to(ROOT)).replace('\\','/') for p in decisive_sources()],'reward_fingerprint':reward_fp,'action_model_version':'a3-capabilities-v2','training_seeds':training_seeds,'evaluation_seeds':eval_seeds,'evaluation_seed_fingerprint':seed_set_fingerprint(eval_seeds),'hyperparameters':HYPER,'checkpoint_episodes':CHECKPOINTS,'figures':[{'filename':name,'source_csv':src} for name,src in sorted(figure_sources.items())],'artifacts':{str(p.relative_to(out)).replace('\\','/'):sha256_file(p) for p in artifacts}}
    write_json(out/'figure_manifest.json',manifest); write_json(ROOT/args.output_dir/'current.json',{'run_id':run_id,'relative_path':run_id})
    print(json.dumps({'run_id':run_id,'output':str(out),'summary':summary},indent=2)); return 0

if __name__=='__main__': raise SystemExit(main())
