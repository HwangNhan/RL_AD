"""Bounded, reproducible experiments for the nonlinear modeled-risk objective."""
from collections import deque
from copy import deepcopy
import random
import statistics
from time import perf_counter
from rladpath.risk import RiskEnv,RiskProfile,score_path
from rladpath.agents.qlearning import QLearningAgent
from rladpath.planning import plan,survey,replay
from rladpath.security import rank_choke_points,remediate
from rladpath.env.attack_path_env import AttackPathEnv


def exact_reference(env,max_states=2000,max_seconds=2):
    if max_states<1 or max_seconds<=0:raise ValueError('Positive exact-reference resource budgets required')
    clock=perf_counter();queue=deque([(env.initial_state(),[])]);seen=set();best=None;best_success=None;maximum=0
    status='unreachable';reason=None
    while queue:
        if len(seen)>=max_states or perf_counter()-clock>=max_seconds:
            status='inconclusive';reason='state_or_time_budget';break
        state,path=queue.popleft()
        if state in seen:continue
        seen.add(state)
        if env.is_goal(state) or len(path)>=env.max_steps or not env.get_available_actions(state):
            score=score_path(env.base,path,env.profile);maximum=max(maximum,score['expected_goal_value'])
            if best is None or score['path_value']>best['path_value']:best=score
            if score['success'] and (best_success is None or score['path_value']>best_success['path_value']):best_success=score
            continue
        for aid in env.get_available_actions(state):
            nxt,_,term,trunc,info=env.transition(state,aid,len(path))
            queue.append((nxt,path+[aid]))
            if len(queue)>max_states*4:status='inconclusive';reason='frontier_budget';break
        if status=='inconclusive':break
    if status!='inconclusive' and best_success is not None:status='optimal'
    return {'status':status,'score':best,'best_successful_score':best_success,'reachable':None if status=='inconclusive' else best_success is not None,
            'maximum_expected_goal_value':maximum if status!='inconclusive' else None,
            'expanded_states':len(seen),'seconds':perf_counter()-clock,'limit_reason':reason,
            'objective':'max nonlinear episode return on augmented state, including terminal failure penalties','optimality_proven':status!='inconclusive',
            'limits':{'max_states':max_states,'max_seconds':max_seconds}}


def posture_change(before,after):
    result={'metric':'maximum modeled undetected successful goal value over legal paths within horizon',
            'scope':'one source/target/goal, fixed valuation assumptions; not organization-wide security posture',
            'percent_reduction':None,'absolute_reduction':None}
    if before['status'] not in ('optimal','unreachable') or after['status'] not in ('optimal','unreachable'):
        return {**result,'status':'inconclusive'}
    value=lambda r:0 if r['status']=='unreachable' else r.get('maximum_expected_goal_value',r['score']['expected_goal_value'])
    b,a=value(before),value(after)
    if b==0:return {**result,'status':'undefined_zero_baseline','before':b,'after':a}
    return {**result,'status':'complete_modeled_comparison','before':b,'after':a,
            'absolute_reduction':b-a,'percent_reduction':100*(b-a)/b}


def evaluate_risk(base,profile,agent=None,random_seed=None):
    clock=perf_counter()
    if agent is not None:
        before=(deepcopy(agent.q_table),agent.rng.getstate(),agent.epsilon,agent.env.get_tabular_state(),deepcopy(agent.env.history))
        raw=agent.evaluate();path=[a['action_id'] for a in raw['actions']]
        if before!=(agent.q_table,agent.rng.getstate(),agent.epsilon,agent.env.get_tabular_state(),agent.env.history):
            raise AssertionError('Evaluation changed learner/environment state')
    else:
        state=frozenset({base.entry_node});path=[];rng=random.Random(random_seed)
        for depth in range(base.max_steps):
            if base.is_goal(state):break
            available=base.get_available_actions(state)
            if not available:break
            aid=rng.choice(sorted(available));path.append(aid)
            state,_,term,trunc,_=base.transition(state,aid,depth)
            if term or trunc:break
    return {**score_path(base,path,profile),'evaluation_seconds':perf_counter()-clock,
            'evaluation_exploration':0 if agent else 'uniform_random',
            'tie_breaking':'sorted stable action ID' if agent else 'private seeded RNG'}


def summary(rows):
    def stats(xs):return {'n':len(xs),'mean':statistics.mean(xs) if xs else None,'sample_sd':statistics.stdev(xs) if len(xs)>1 else None}
    result={}
    for method in ('random','untrained','trained'):
        values=[r[method] for r in rows if method in r];good=[r for r in values if r['success']]
        result[method]={'attempted':len(rows),'evaluated':len(values),'successes':len(good),
                        'success_rate':len(good)/len(values) if values else None,
                        'successful_path_length':stats([r['path_length'] for r in good]),
                        'successful_path_value':stats([r['path_value'] for r in good]),
                        'successful_detection_probability':stats([r['cumulative_detection_probability'] for r in good]),
                        'observed_return':stats([r['total_reward'] for r in values]),
                        'evaluation_seconds':stats([r['evaluation_seconds'] for r in values])}
    return result


def risk_benchmark(base,config,dataset_id,seeds=(42,43,44,45,46),episodes=1000,
                   checkpoint_every=100,max_states=2000,max_seconds=2,training_seconds=20,
                   remediation_limit=3,alpha=.1,epsilon_start=1,epsilon_min=.05,epsilon_decay=.995,
                   max_paths=25,path_methods=('survey','bfs','dijkstra','untrained','random','trained')):
    if not seeds or len(set(seeds))!=len(seeds) or min(episodes,checkpoint_every)<1 or training_seconds<=0:
        raise ValueError('Distinct seeds and positive training/checkpoint budgets required')
    if max_paths<1 or not 0<=remediation_limit<=20 or not path_methods or set(path_methods)-{'survey','bfs','dijkstra','untrained','random','trained'}:
        raise ValueError('Invalid path sampling or remediation budget')
    profile=RiskProfile(config,base.actions_dict,dataset_id);clock=perf_counter()
    bfs=plan(base,'bfs',max_states=max_states,max_seconds=max_seconds)
    try:dijkstra=plan(base,'dijkstra',profile.dijkstra_costs(),max_states,max_seconds)
    except ValueError as exc:dijkstra={'status':'unsupported_infinite_log_cost','reachable':None,'path':None,'path_length':None,'reason':str(exc)}
    for result in (bfs,dijkstra):result['score']=score_path(base,result['path'],profile) if result['reachable'] else None
    reference=exact_reference(RiskEnv(base,profile),max_states,max_seconds)
    exploration=survey(base,max_states,max_seconds,max_paths);rows=[];last_agent=None
    criterion={'name':'successful_greedy_policy_stability','window_checkpoints':3,
               'rule':'3 consecutive independently evaluated successful checkpoints with identical action sequence',
               'interpretation':'Finite-window policy stability, not proof of Q convergence or optimality'}
    for seed in seeds:
        row={'seed':seed,'status':'running','evaluation_status':'not_evaluated','configured_episodes':episodes,'checkpoints':[]}
        rows.append(row)
        try:
            agent=QLearningAgent(RiskEnv(base,profile),alpha,1,epsilon_start,epsilon_min,epsilon_decay,seed)
            row['untrained']=evaluate_risk(base,profile,agent)
            row['random']=evaluate_risk(base,profile,random_seed=seed+1000003)
            started=perf_counter();first_stable=None
            for episode in range(1,episodes+1):
                if perf_counter()-started>=training_seconds:break
                agent.train(1)
                if episode%checkpoint_every==0 or episode==episodes:
                    evaluation=evaluate_risk(base,profile,agent)
                    row['checkpoints'].append({'episode':episode,'evaluation':evaluation,
                                               'recent_training_mean_return':statistics.mean(h['episode_return'] for h in agent.history[-checkpoint_every:])})
                    window=row['checkpoints'][-criterion['window_checkpoints']:]
                    if first_stable is None and len(window)==criterion['window_checkpoints'] and all(c['evaluation']['success'] for c in window) and len({tuple(c['evaluation']['path']) for c in window})==1:first_stable=episode
            row['trained']=evaluate_risk(base,profile,agent)
            row['trained']['reference_optimality_gap']=(reference['score']['path_value']-row['trained']['path_value']) if reference['optimality_proven'] else None
            row['trained']['matches_reference']=abs(row['trained']['reference_optimality_gap'])<1e-6 if row['trained']['reference_optimality_gap'] is not None else None
            row['training_seconds']=perf_counter()-started;row['recorded_episodes']=len(agent.history)
            row['training_history']=agent.history
            final_window=row['checkpoints'][-criterion['window_checkpoints']:]
            final_stable=len(final_window)==criterion['window_checkpoints'] and all(c['evaluation']['success'] for c in final_window) and len({tuple(c['evaluation']['path']) for c in final_window})==1
            row['stability']={'criterion':criterion,'criterion_met':final_stable,'first_matching_episode':first_stable,'ever_met':first_stable is not None}
            row['q_table']=[{'state':state.to_record(),'action_id':aid,'q':q} for (state,aid),q in sorted(agent.q_table.items(),key=lambda kv:(tuple(sorted(kv[0][0].controlled)),tuple(sorted(kv[0][0].executed)),kv[0][1]))]
            row['initial_action_ranking']=[{'action_id':aid,'q':agent.q_table.get((agent.env.initial_state(),aid),0)} for aid in agent.env.get_available_actions(agent.env.initial_state())]
            row['evaluation_status']='evaluated_successful' if row['trained']['success'] else 'evaluated_unsuccessful'
            row['status']='completed' if len(agent.history)==episodes else 'training_budget_exhausted'
            last_agent=agent
        except Exception as exc:row.update(status='error',evaluation_status='error',error={'type':type(exc).__name__,'message':str(exc)})
    paths=list(exploration['paths']) if 'survey' in path_methods else []
    for method,result in [('bfs',bfs),('dijkstra',dijkstra)]:
        if method in path_methods and result['reachable']:paths.append(result['path'])
    for row in rows:
        for method in ('random','untrained','trained'):
            if method in path_methods and row.get(method,{}).get('success'):paths.append(row[method]['path'])
    selected=set(sorted(set(tuple(path) for path in paths))[:max_paths]);observed_unique=len(set(tuple(path) for path in paths))
    paths=[path for path in paths if tuple(path) in selected]
    ranking=rank_choke_points(base,paths);simulations=[]
    ranking['sampling']={'methods':list(path_methods),'max_unique_paths':max_paths,'unique_paths_observed':observed_unique,
                         'truncated':observed_unique>max_paths,'scope':'one source/target/goal; evaluation and survey only'}
    for candidate in [r for r in ranking['ranking'] if r['kind'] in ('action','membership')][:remediation_limit]:
        graph,actions=remediate(base.G,candidate)
        after_base=AttackPathEnv(graph,actions,base.entry_node,base.target_node,base.max_steps,base.goal_mode)
        after_config=deepcopy(config);after_config['by_action']={k:v for k,v in config.get('by_action',{}).items() if k in actions}
        after_profile=RiskProfile(after_config,actions,dataset_id)
        after_reference=exact_reference(RiskEnv(after_base,after_profile),max_states,max_seconds)
        old=None
        if last_agent is not None:
            old_agent=QLearningAgent(RiskEnv(after_base,after_profile),gamma=1,seed=last_agent.seed)
            old_agent.q_table=last_agent.q_table.copy();old=evaluate_risk(after_base,after_profile,old_agent)
        simulations.append({'candidate':candidate,'simulation_only':True,'before_reference':reference,'after_reference':after_reference,
                            'posture':posture_change(reference,after_reference),'after_bfs':plan(after_base,'bfs',max_states=max_states,max_seconds=max_seconds),
                            'old_policy_evaluation':old,'policy_mode':'old Q-table with legal action masking; no retraining'})
    return {'analysis_schema_version':1,'reward_profile':'RISK_UTILITY_V1','action_model_version':base.G.graph.get('action_model_version','a1-capabilities-v2'),
            'source_id':base.entry_node,'target_id':base.target_node,'goal_mode':base.goal_mode,'max_steps':base.max_steps,
            'goal_interpretation':'replication capability, not Domain Admin' if base.G.nodes[base.target_node].get('type')=='Domain' else 'conditional modeled '+base.goal_mode,
            'state_model':'RiskState(controlled object IDs, executed action IDs); stationary independent action valuation',
            'risk_model':{**profile.config,'sha256':profile.fingerprint},'risk_matrix':profile.matrix(base.actions_dict),
            'bfs':bfs,'dijkstra':dijkstra,'exact_utility_reference':reference,'trainability':exploration,'runs':rows,'summary':summary(rows),
            'security_choke_points':ranking,'remediation':simulations,'analysis_seconds':perf_counter()-clock,
            'stability_criterion':criterion,'episodes_to_convergence':None,
            'hyperparameters':{'alpha':alpha,'gamma':1,'epsilon_start':epsilon_start,'epsilon_min':epsilon_min,'epsilon_decay':epsilon_decay,'episodes':episodes},
            'objective_note':'Q-learning maximizes nonlinear expected goal value minus effort/detection penalties at gamma=1. BFS minimizes action count. Dijkstra minimizes additive log cost. Exact bounded reference matches RL objective.',
            'limits':{'max_states':max_states,'max_paths':max_paths,'remediation_limit':remediation_limit,'planner_seconds':max_seconds,'training_seconds_per_seed':training_seconds},
            'limitations':['Risk inputs are '+profile.config['status']+'; no measured enterprise detection probability',
                           'Independent stationary action outcomes; correlated detection unsupported',
                           'Probabilities score legal paths; no stochastic exploit or SOC execution',
                           'Posture is modeled and scoped to one pair, not organization-wide','Policy stability is not convergence proof']}
