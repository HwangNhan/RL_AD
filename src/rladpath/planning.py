"""Resource-bounded planners over the production controlled-state transition."""
from collections import deque
import heapq
import itertools
import math
from time import perf_counter


def checked_costs(env, config=None):
    config = config or {'version':'unit-action-v1','units':'modeled action','by_type':{}}
    if not isinstance(config,dict) or not config.get('version') or not config.get('units'):
        raise ValueError('Cost config requires version and units')
    if set(config)-{'version','units','by_type','by_action'}:
        raise ValueError('Unsupported cost configuration field; measured risk is not available')
    by_type,by_action=config.get('by_type',{}),config.get('by_action',{})
    known_types={a['type'] for a in env.actions_dict.values()}
    if set(by_type)-known_types or set(by_action)-set(env.actions_dict):
        raise ValueError('Cost config references unknown action/type')
    for value in [*by_type.values(),*by_action.values()]:
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
            raise ValueError('Dijkstra costs must be finite and nonnegative')
    return {aid:float(by_action.get(aid,by_type.get(a['type'],1))) for aid,a in env.actions_dict.items()}


def plan(env, algorithm='bfs', cost_config=None, max_states=5000, max_seconds=2):
    if algorithm not in ('bfs','dijkstra') or max_states<1 or max_seconds<=0:
        raise ValueError('Invalid planner algorithm/resource budget')
    costs=checked_costs(env,cost_config)
    clock=perf_counter();counter=itertools.count()
    initial=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
    queue=[(0,next(counter),initial,[],0)];best={(initial,0):0};expanded=0;transitions=0
    while queue:
        if expanded>=max_states or perf_counter()-clock>=max_seconds:
            elapsed = perf_counter()-clock
            return {'status':'inconclusive','reachable':None,'path':None,'path_length':None,
                    'total_cost':None,'expanded_states':expanded,'transitions':transitions,'seconds':elapsed,
                    'elapsed_seconds':elapsed,'frontier_size':len(queue),'max_states':max_states,'max_seconds':max_seconds,
                    'limit_reason':'max_states' if expanded>=max_states else 'max_seconds'}
        score,_,state,path,depth=heapq.heappop(queue)
        if score!=best.get((state,depth)):continue
        expanded+=1
        if env.is_goal(state):
            elapsed = perf_counter()-clock
            return {'status':'found','reachable':True,'path':path,'path_length':len(path),
                    'total_cost':sum(costs[a] for a in path),'expanded_states':expanded,'transitions':transitions,'seconds':elapsed,
                    'elapsed_seconds':elapsed,'frontier_size':len(queue),'max_states':max_states,'max_seconds':max_seconds}
        if depth>=env.max_steps:continue
        for aid in env.get_available_actions(state):
            if len(queue)>=max_states*4:
                elapsed = perf_counter()-clock
                return {'status':'inconclusive','reachable':None,'path':None,'path_length':None,
                        'total_cost':None,'expanded_states':expanded,'transitions':transitions,'seconds':elapsed,
                        'elapsed_seconds':elapsed,'frontier_size':len(queue),'max_states':max_states,'max_seconds':max_seconds,
                        'limit_reason':'frontier_budget'}
            transitions+=1
            nxt,_,terminated,truncated,info=env.transition(state,aid,depth)
            if (terminated or truncated) and not info['reached_target']:continue
            candidate=score+(1 if algorithm=='bfs' else costs[aid]);key=(nxt,depth+1)
            if candidate<best.get(key,float('inf')):
                best[key]=candidate
                heapq.heappush(queue,(candidate,next(counter),nxt,path+[aid],depth+1))
    elapsed = perf_counter()-clock
    return {'status':'unreachable','reachable':False,'path':None,'path_length':None,
            'total_cost':None,'expanded_states':expanded,'transitions':transitions,'seconds':elapsed,
            'elapsed_seconds':elapsed,'frontier_size':0,'max_states':max_states,'max_seconds':max_seconds}


def replay(env, path):
    state=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
    total=discounted=0.0;reason='goal' if env.is_goal(state) else 'ongoing'
    if reason=='ongoing' and not env.get_available_actions(state):reason='dead_end';total=discounted=env.DEAD_END_PENALTY
    for depth,aid in enumerate(path):
        if reason!='ongoing':raise ValueError('Path continues after completion')
        state,reward,term,trunc,info=env.transition(state,aid,depth)
        if not info['valid_action']:raise ValueError('Path contains unavailable action')
        total+=reward;discounted+=(.9**depth)*reward
        reason=info['termination_reason'] if term or trunc else 'ongoing'
    if reason=='ongoing':reason='incomplete'
    return {'success':env.is_goal(state),'path_length':len(path),'total_reward':total,
            'discounted_return_gamma_0_9':discounted,'termination_reason':reason}


def survey(env, max_states=2000, max_seconds=2, max_paths=25):
    if min(max_states,max_paths)<1 or max_seconds<=0:raise ValueError('Invalid survey budget')
    clock=perf_counter()
    initial=env.initial_state() if hasattr(env,'initial_state') else frozenset({env.entry_node})
    queue=deque([(initial,[],0)])
    seen=set();paths=[];branches=[];dead=[];cutoffs=0;complete=True;limit_reason=None
    while queue:
        if len(seen)>=max_states or len(paths)>=max_paths or perf_counter()-clock>=max_seconds:
            complete=False
            limit_reason='max_states' if len(seen)>=max_states else 'max_paths' if len(paths)>=max_paths else 'max_seconds'
            break
        state,path,depth=queue.popleft();key=(state,depth)
        # Keep alternate action sequences, while state statistics count unique states.
        if env.is_goal(state):
            if path not in paths:paths.append(path)
            continue
        available=env.get_available_actions(state)
        if key not in seen:
            seen.add(key)
            if len(available)>1:branches.append({'state':sorted(state),'depth':depth,'valid_actions':available})
            if not available:dead.append({'state':sorted(state),'depth':depth,'reason':'action_exhaustion'})
        if depth>=env.max_steps:cutoffs+=1;continue
        for aid in available:
            if len(queue)>=max_states*4:
                complete=False;limit_reason='frontier_budget';queue.clear();break
            nxt,_,term,trunc,info=env.transition(state,aid,depth)
            if term and not info['reached_target']:
                dead.append({'state':sorted(nxt),'depth':depth+1,'reason':'action_exhaustion'})
            elif trunc:cutoffs+=1
            else:queue.append((nxt,path+[aid],depth+1))
    return {'status':'complete' if complete else 'inconclusive','surveyed_states':len(seen),
            'limit_reason':limit_reason,
            'initial_goal':env.is_goal(initial),'initial_valid_actions':len(env.get_available_actions(initial)),
            'branching_states':branches,'dead_end_observations':dead,'budget_cutoff_observations':cutoffs,
            'paths':paths,'unique_paths_found':len(paths),'seconds':perf_counter()-clock,
            'limits':{'max_states':max_states,'max_seconds':max_seconds,'max_paths':max_paths},
            'interpretation':'Paths are bounded samples, not all attack paths or independent training episodes.'}
