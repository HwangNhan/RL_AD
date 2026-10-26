"""Analysis stages sharing the production model, learner and transition semantics."""
from collections import Counter
from rladpath.rewards import reward_contract
from copy import deepcopy
import random
import statistics
from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.actions.evidence import action_evidence, action_dependency
from rladpath.planning import plan, survey, replay, checked_costs
from rladpath.security import rank_choke_points, remediate, analysis_scope


def evaluate(env, agent=None, random_seed=None, cost_config=None, gamma=.9):
    start=perf_counter()
    if agent is not None:
        raw=agent.evaluate();path=[a['action_id'] for a in raw['actions']]
    else:
        rng=random.Random(random_seed)
        state=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
        path=[]
        for depth in range(env.max_steps):
            if env.is_goal(state):break
            available=env.get_available_actions(state)
            if not available:break
            aid=rng.choice(sorted(available));path.append(aid)
            state,_,term,trunc,_=env.transition(state,aid,depth)
            if term or trunc:break
    return {**score_path(env,path,cost_config,gamma),
            'evaluation_seconds':perf_counter()-start,'evaluation_exploration':0 if agent else 'uniform_random',
            'tie_breaking':'sorted stable action ID' if agent else 'private seeded RNG'}


def score_path(env, path, cost_config=None, gamma=.9):
    """Replay and score planner/policy paths with identical rewards, costs and discount."""
    costs=checked_costs(env,cost_config)
    result=replay(env,path)
    state=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
    evidence=[];discounted=0.0;breakdown=[]
    for depth,aid in enumerate(path):
        evidence.append(action_evidence(env.G,env.actions_dict[aid],state))
        state,reward,_,_,info=env.transition(state,aid,depth);discounted+=(gamma**depth)*reward
        if 'reward_breakdown' in info:breakdown.append({'action_id':aid,'step':depth+1,**info['reward_breakdown']})
    if not path and result['termination_reason']=='dead_end':discounted=env.DEAD_END_PENALTY
    return {**result,'path':list(path),'total_cost':sum(costs[a] for a in path),
            'discounted_return':discounted,'gamma':gamma,'action_evidence':evidence,
            'reward_breakdown':breakdown,'initial_dead_end_reward':env.DEAD_END_PENALTY if not path and result['termination_reason']=='dead_end' else 0}


def collection_equivalence(before, after):
    required=['collector_account','collector_host','sharphound_version','collection_methods']
    a,b=before.get('collection') or {},after.get('collection') or {}
    def known(value):
        if isinstance(value,list):return bool(value) and all(known(v) for v in value)
        return value is not None and str(value).strip().lower() not in ('','unknown','null','none')
    checks={field: bool(known(a.get(field)) and known(b.get(field)) and a[field]==b[field]) for field in required}
    checks['reviewed_completeness']=a.get('completeness')=='reviewed_complete' and b.get('completeness')=='reviewed_complete'
    checks['host_availability']=bool(before.get('availability') and before.get('availability')==after.get('availability'))
    checks['collection_times_present']=all(known(c.get(field)) for c in (a,b) for field in ('utc_started','utc_completed'))
    checks['errors_absent']=not (before.get('availability') or {}).get('errors') and not (after.get('availability') or {}).get('errors')
    checks['matched_conditions_reviewed']=bool(before.get('matched_conditions_reviewed') is True and after.get('matched_conditions_reviewed') is True
                                               and before.get('collection_condition_id')
                                               and before.get('collection_condition_id')==after.get('collection_condition_id'))
    return {'status':'equivalent' if all(checks.values()) else 'inconclusive','checks':checks,
            'baseline_time':a.get('utc_started'),'snapshot_time':b.get('utc_started'),
            'time_proximity_review':'manual_review_required','comparison_validity':'limited',
            'note':'Equal fields do not establish a matched collection; active scenario changes require review.'}


def analyze(env, seeds=(42,43,44,45,46), episodes=500, cost_config=None,
            max_states=2000, max_seconds=2, max_paths=25, training_seconds=20,
            remediation_limit=3, alpha=.1, gamma=.9, epsilon_start=1,
            epsilon_min=.05, epsilon_decay=.995,
            path_methods=('survey','bfs','dijkstra','untrained','random','trained'), model_sink=None,
            exploration_strategy=None, reverse_episode_replay=None):
    if not seeds or len(set(seeds))!=len(seeds) or episodes<1 or training_seconds<=0:
        raise ValueError('Distinct nonempty seeds, positive episodes and training budget required')
    costs=checked_costs(env,cost_config);clock=perf_counter()
    if not path_methods or set(path_methods)-{'survey','bfs','dijkstra','untrained','random','trained'}:
        raise ValueError('Unknown or empty path sampling methods')
    def make_env(graph=None, actions=None):
        return env.clone(graph, actions) if hasattr(env, 'clone') else AttackPathEnv(
            graph or env.G, actions or env.actions_dict, env.entry_node, env.target_node, env.max_steps, env.goal_mode,
            goal_spec=getattr(env, 'goal_spec', None), action_model_version=getattr(env, 'action_model_version', None)
        )
    bfs=plan(env,'bfs',cost_config,max_states,max_seconds)
    dijkstra=plan(env,'dijkstra',cost_config,max_states,max_seconds)
    trainability=survey(env,max_states,max_seconds,max_paths)
    trainability.update(graph_nodes=env.G.number_of_nodes(),graph_edges=env.G.number_of_edges(),
                        action_candidates=len(env.actions_dict),bfs=bfs)
    for result in (bfs,dijkstra):
        if result['reachable'] is True:result['score']=score_path(env,result['path'],cost_config,gamma)
    records=[];agents={}
    state_record=lambda state:state.to_canonical() if hasattr(state,'to_canonical') else sorted(state)
    is_a3 = getattr(env, 'is_a3', False) or getattr(env, 'action_model_version', None) in ('a3-capabilities-v2', 'a3-domain-auth-v1')
    strategy = exploration_strategy or ('type_balanced' if is_a3 else 'epsilon_greedy')
    rev_replay = reverse_episode_replay if reverse_episode_replay is not None else (True if is_a3 else False)
    for seed in seeds:
        row={'seed':seed,'status':'running','evaluation_status':'not_evaluated','configured_episodes':episodes}
        records.append(row)
        try:
            agent = QLearningAgent(
                make_env(), alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, seed,
                exploration_strategy=strategy,
                reverse_episode_replay=rev_replay
            )
            init_s=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
            row['initial_q_values_before']=[{'state':state_record(init_s),'action_id':aid,'q':0,'training_visits':0}
                                           for aid in env.get_available_actions(init_s)]
            row['untrained']=evaluate(agent.env,agent,cost_config=cost_config,gamma=gamma)
            row['random']=evaluate(make_env(),random_seed=seed+1000003,cost_config=cost_config,gamma=gamma)
            start=perf_counter();coverage=Counter();original_step=agent.env.step;reward_trace=[]
            def observed_step(aid):
                key=(agent.env.get_tabular_state(),aid);coverage[key]+=1
                result=original_step(aid)
                if 'reward_breakdown' in result[-1]:
                    reward_trace.append({'episode':len(agent.history)+1,'step':result[-1]['step_count'],'action_id':aid,**result[-1]['reward_breakdown']})
                return result
            agent.env.step=observed_step
            for _ in range(episodes):
                if perf_counter()-start>=training_seconds:break
                agent.train(1)
            row['training_history']=deepcopy(agent.history)
            row['reward_trace']=reward_trace
            row['training_interactions']=sum(h['episode_length'] for h in agent.history)
            row['state_action_visits']=[{'state':state_record(key[0]),'action_id':key[1],'visits':count} for key,count in coverage.items()]
            row['training_seconds']=perf_counter()-start;row['recorded_episodes']=len(agent.history)
            row['training_episode_success_rate']=statistics.mean(h['success'] for h in agent.history) if agent.history else None
            row['training_mean_return']=statistics.mean(h['episode_return'] for h in agent.history) if agent.history else None
            before=(deepcopy(agent.q_table),agent.rng.getstate(),agent.epsilon)
            row['trained']=evaluate(agent.env,agent,cost_config=cost_config,gamma=gamma)
            if before!=(agent.q_table,agent.rng.getstate(),agent.epsilon):raise AssertionError('Evaluation mutated training state')
            initial=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
            row['initial_q_values']=[{'state':state_record(initial),'action_id':aid,'q':agent.q_table.get((initial,aid),0),
                                     'training_visits':coverage[(initial,aid)]}
                                    for aid in env.get_available_actions(initial)]
            row['q_table_entries']=len(agent.q_table)
            trained_succ = bool(row['trained'].get('success'))
            replayed_ok = False
            if trained_succ and row['trained'].get('path'):
                try:
                    replayed_ok = bool(replay(agent.env, row['trained']['path']).get('success'))
                except Exception:
                    replayed_ok = False
            row['replay_verified'] = replayed_ok
            if trained_succ and replayed_ok:
                row['representative_successful_path'] = {
                    'action_ids': row['trained']['path'],
                    'length': len(row['trained']['path']),
                    'success': True,
                    'actions': [
                        {
                            'action_id': aid,
                            'source': env.actions_dict[aid]['source'],
                            'target': env.actions_dict[aid]['target'],
                            'type': env.actions_dict[aid]['type'],
                        }
                        for aid in row['trained']['path']
                    ]
                }
            else:
                row['representative_successful_path'] = None
            row['evaluation_status']='evaluated_successful' if trained_succ and replayed_ok else 'evaluated_unsuccessful'
            row['status']='completed' if len(agent.history)==episodes else 'training_budget_exhausted'
            agents[seed]=agent
            if model_sink is not None:model_sink(seed,agent,row)
        except Exception as exc:
            row['status']='failed';row['error']={'type':type(exc).__name__,'message':str(exc)}
    trainability.update(seeds_evaluated=len(records),records=records)
    paths=list(trainability['paths']) if 'survey' in path_methods else []
    for method,result in [('bfs',bfs),('dijkstra',dijkstra)]:
        if method in path_methods and result['reachable'] is True:paths.append(result['path'])
    for record in records:
        for method in ('random','untrained','trained'):
            if method in path_methods and record.get(method,{}).get('success'):
                paths.append(record[method]['path'])
    observed_unique=len(set(tuple(path) for path in paths))
    selected=set(sorted(set(tuple(path) for path in paths))[:max_paths])
    selected_paths=[path for path in paths if tuple(path) in selected]
    ranking=rank_choke_points(env,selected_paths)
    ranking['sampling']={'methods':list(path_methods),'max_unique_paths':max_paths,
                         'unique_paths_observed':observed_unique,
                         'truncated':observed_unique>max_paths or ('survey' in path_methods and trainability['status']=='inconclusive'),
                         'survey_status':trainability['status'],
                         'scope':'one entry/target/goal/horizon; replay-validated survey and evaluation paths only'}
    scope=analysis_scope(env);simulations=[];interventions={}
    for candidate in [row for row in ranking['ranking'] if row['remediable']]:
        if candidate['kind']=='permission':change=candidate['permission']
        elif candidate['kind']=='membership':change={k:candidate['edge'][k] for k in ('source','target','relation')}
        else:
            action=candidate['action'];change=action_dependency(action)
            if change is None:change={'node':action['target'],'action_type':action['type'],
                'properties':['hasspn','serviceprincipalnames'] if action['type']=='KERBEROAST' else ['dontreqpreauth']}
        key=repr(sorted(change.items()))
        if key not in interventions:interventions[key]={'candidate':candidate,'change':change,'aliases':[]}
        interventions[key]['aliases'].append(candidate['id'])
    for intervention in list(interventions.values())[:remediation_limit]:
        candidate=intervention['candidate']
        sim_graph,sim_actions=remediate(env.G,candidate)
        sim_env=make_env(sim_graph,sim_actions)
        # Preserve every surviving action's original cost; deleted action overrides no longer apply.
        sim_costs={'version':(cost_config or {}).get('version','unit-action-v1'),
                   'units':(cost_config or {}).get('units','modeled action'),
                   'by_action':{aid:costs[aid] for aid in sim_actions if aid in costs}}
        after_bfs=plan(sim_env,'bfs',sim_costs,max_states,max_seconds)
        after_dijkstra=plan(sim_env,'dijkstra',sim_costs,max_states,max_seconds)
        for result in (after_bfs,after_dijkstra):
            if result['reachable'] is True:result['score']=score_path(sim_env,result['path'],sim_costs,gamma)
        if after_bfs['reachable'] is None:conclusion='inconclusive'
        elif after_bfs['reachable'] is True:conclusion='alternative_found'
        elif bfs['reachable'] is True:conclusion='blocked_within_horizon'
        elif bfs['reachable'] is False:conclusion='already_unreachable'
        else:conclusion='before_inconclusive'
        survived=0
        for path in ranking['validated_paths']:
            try:survived+=bool(replay(sim_env,path)['success'])
            except ValueError:pass
        policies=[]
        for seed,original in agents.items():
            masked=QLearningAgent(
                sim_env.clone(), gamma=gamma, seed=seed,
                exploration_strategy=getattr(original, 'exploration_strategy', 'epsilon_greedy'),
                reverse_episode_replay=getattr(original, 'reverse_episode_replay', False)
            )
            masked.q_table=original.q_table.copy()
            policies.append({'seed':seed,**evaluate(masked.env,masked,cost_config=sim_costs,gamma=gamma)})
        simulations.append({'candidate':candidate,'candidate_id':candidate['id'],'kind':candidate['kind'],
                            'scope':scope,'simulation_only':True,'change':intervention['change'],
                            'equivalent_candidate_ids':intervention['aliases'],
                            'before_bfs':bfs,'before_dijkstra':dijkstra,'after_bfs':after_bfs,'bfs_after':after_bfs,
                            'after_dijkstra':after_dijkstra,'conclusion':conclusion,
                            'sample_replay':{'total':ranking['unique_paths'],'survived':survived,
                                             'invalidated':ranking['unique_paths']-survived},
                            'old_policy_evaluations':policies,'old_policy_evaluation':policies[-1] if policies else None,
                            'policy_mode':'old Q-tables with legal action masking; no retraining',
                            'global_choke_point_claim':False})
    summaries={}
    for method in ('untrained','random','trained'):
        values=[r[method] for r in records if method in r];successes=[v for v in values if v['success']]
        stats=lambda xs:{'n':len(xs),'mean':statistics.mean(xs) if xs else None,
                         'sample_sd':statistics.stdev(xs) if len(xs)>1 else None}
        summaries[method]={'evaluated':len(values),'attempted':len(records),'successes':len(successes),
                           'success_rate':len(successes)/len(values) if values else None,
                           'successful_path_length':stats([v['path_length'] for v in successes]),
                           'observed_return':stats([v['total_reward'] for v in values]),
                           'discounted_return':stats([v['discounted_return'] for v in values]),
                           'total_cost':stats([v['total_cost'] for v in values]),
                           'evaluation_seconds':stats([v['evaluation_seconds'] for v in values])}

    eligible = [r for r in records if r.get('representative_successful_path') is not None]
    if eligible:
        eligible.sort(key=lambda r: r['trained'].get('discounted_return', 0.0))
        chosen_r = eligible[len(eligible) // 2]
        rep_sel = {
            'rule': 'median_successful_return',
            'eligible': 'replay_passed_successful_runs',
            'selected_seed': chosen_r['seed'],
            'representative_successful_path': chosen_r['representative_successful_path'],
        }
    else:
        rep_sel = {
            'rule': 'median_successful_return',
            'eligible': 'replay_passed_successful_runs',
            'selected_seed': None,
            'representative_successful_path': None,
        }

    return {'analysis_schema_version':1,'scope':scope,
            'state_model':'ADState(controlled principals, added memberships, tickets, remaining steps)' if env.is_a3 else 'frozenset of directly controlled object IDs; membership closure derived',
            'source_id':env.entry_node,'target_id':env.target_node,'goal_mode':env.goal_mode,
            'goal_spec':env.goal_spec,'max_steps':env.max_steps,
            'goal_interpretation':'replication capability, not Domain Admin membership' if env.G.nodes[env.target_node].get('type')=='Domain' else 'modeled '+env.goal_mode,
            'action_model_version': getattr(env, 'action_model_version', 'a1-capabilities-v2'),'reward_profile':reward_contract(env)['profile'] if env.reward_config else 'R1',
            'reward_configuration_version':reward_contract(env)['version'],'reward_contract':reward_contract(env),'cost_model':cost_config or {'version':'unit-action-v1','units':'modeled action'},
            'hyperparameters':{
                'alpha':alpha,'gamma':gamma,'epsilon_start':epsilon_start,'epsilon_min':epsilon_min,'epsilon_decay':epsilon_decay,
                'episodes':episodes,'exploration_strategy':strategy,'exploration':strategy,
                'reverse_episode_replay':rev_replay,'reverse_replay_enabled':rev_replay,
                'reverse_replay_passes':1 if rev_replay else 0,'replay_mode':'reverse_episode' if rev_replay else 'none',
            },
            'objective_note':'BFS minimizes action count; Dijkstra additive cost; Q-learning discounted R1. Compare objectives explicitly.',
            'comparison_protocol':{'shared_scope':scope,'gamma':gamma,
                'rewards':{'goal':env.GOAL_REWARD,'step':env.STEP_PENALTY,
                           'dead_end':env.DEAD_END_PENALTY,'invalid_action':env.INVALID_ACTION_PENALTY},
                'path_scoring':'Identical replay, reward, discount and action cost for planners and policies',
                'compute_budget_note':'Planner state/time caps and RL episode/training-time caps are separate; no equal-compute or superiority claim'},
            'comparison':{
                'valid': False,
                'reason': 'BFS/Dijkstra tối ưu số bước/chi phí tĩnh; Q-learning tối ưu discounted return; chưa cùng evaluation contract.'
            },
            'representative_policy_selection': rep_sel,
            'modeled_detection_risk':None,'bfs':bfs,'dijkstra':dijkstra,'trainability':trainability,
            'runs':records,'summary':summaries,'security_choke_points':ranking,'remediation':simulations,
            'independent_interventions_simulated':len(simulations),
            'episodes_to_convergence':None,'analysis_seconds':perf_counter()-clock,
            'limits':{'max_states':max_states,'max_paths':max_paths,'planner_seconds':max_seconds,'training_seconds_per_seed':training_seconds},
            'limitations':['Controlled lab/synthetic model, not enterprise representativeness','No exploit executed or success probability measured',
                           'Sampled paths and bounded state-space search','No measured detection risk; no convergence claim']}
