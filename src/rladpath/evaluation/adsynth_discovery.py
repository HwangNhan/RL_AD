"""Deterministic, resource-bounded ADSynth task discovery in action/state space."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
import networkx as nx

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import replay
from rladpath.risk_profiles import ActionSecurityParameters, resolve_action_security_parameters


ADSYNTH_ACTION_SECURITY_PARAMETERS={
    'HasSession':ActionSecurityParameters(
        success_probability=.90,detection_probability=.40,effort_cost=2.0,
        alert_increment=1,retryable=True,
        parameter_source='ADSynth R3 designed ordinal assumption for modeled session credential access',
        parameter_status='designed_ordinal_assumption',calibrated=False,
        evidence_level='synthetic_provenance_model_assumption'),
}


def stable_digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode('utf-8')).hexdigest()


def bounded_action_paths(env: AttackPathEnv, *, max_states: int, max_seconds: float,
                         min_paths_required: int = 2, max_paths_to_collect: int = 3,
                         clock=perf_counter):
    """Find executable action sequences without converting NetworkX node paths.

    Alternate sequences may reach the same state, so each state/depth pair is
    admitted at most ``max_paths_to_collect`` times. This keeps alternatives while bounding
    cyclic catalogs. Resource exhaustion is never reported as unreachable.
    """
    if (min(max_states,min_paths_required,max_paths_to_collect)<1 or max_seconds<=0
            or min_paths_required>max_paths_to_collect):
        raise ValueError('Discovery limits must be positive')
    started = clock(); initial = env.initial_state()
    queue = deque([(initial, tuple())]); admissions = Counter({(initial, 0): 1})
    paths = []; expanded = transitions = 0; horizon_cutoffs = 0
    def outcome(status,reason,complete,limit_reason=None):
        return {'status':status,'search_complete':complete,'termination_reason':reason,
                'limit_reason':limit_reason,
                'paths':paths,'expanded_states':expanded,'transitions':transitions,
                'horizon_cutoffs':horizon_cutoffs,'seconds':clock()-started}
    def resource_outcome(reason):
        if len(paths)>=min_paths_required:
            return outcome('found','resource_limit_after_minimum_paths',False,reason)
        return outcome('inconclusive',reason,False,reason)
    while queue:
        if expanded >= max_states:
            return resource_outcome('max_states')
        if clock()-started >= max_seconds:
            return resource_outcome('max_seconds')
        state, path = queue.popleft(); expanded += 1
        if env.is_goal(state):
            candidate = list(path)
            if candidate not in paths: paths.append(candidate)
            if len(paths) >= max_paths_to_collect:
                return outcome('found','path_limit_reached',False,'max_paths_to_collect')
            continue
        if len(path) >= env.max_steps:
            horizon_cutoffs += 1; continue
        available = env.get_available_actions(state)
        for action_id in available:
            if clock()-started >= max_seconds:
                return resource_outcome('max_seconds')
            transitions += 1
            next_state, _, terminated, truncated, info = env.transition(state, action_id, len(path))
            next_path = path + (action_id,)
            if info.get('reached_target'):
                candidate = list(next_path)
                if candidate not in paths: paths.append(candidate)
                if len(paths) >= max_paths_to_collect:
                    return outcome('found','path_limit_reached',False,'max_paths_to_collect')
                continue
            if terminated or truncated:
                if truncated: horizon_cutoffs += 1
                continue
            key = (next_state, len(next_path))
            if admissions[key] < max_paths_to_collect:
                admissions[key] += 1; queue.append((next_state, next_path))
    return outcome('found' if paths else 'unreachable','state_space_exhausted',True)


def lower_bound_action_distances(graph, actions, targets, *, horizon: int, goal_mode: str = 'OBJECT_CONTROL'):
    """Cheap over-approximation: MemberOf costs 0 and capabilities cost 1."""
    reverse=nx.DiGraph();reverse.add_nodes_from(graph.nodes)
    def add_reverse(source,target,weight):
        if source not in graph or target not in graph:return
        old=reverse.get_edge_data(target,source,{}).get('weight')
        if old is None or weight<old:reverse.add_edge(target,source,weight=weight)
    for source,target,data in graph.edges(data=True):
        if data.get('relation')=='MemberOf':add_reverse(source,target,0)
    for action in actions.values():
        if goal_mode == 'OBJECT_CONTROL' and action.get('type') == 'KERBEROAST':
            continue
        src = action.get('actor', action.get('source')) if action.get('type') == 'ADD_MEMBER' else action.get('source')
        add_reverse(src, action.get('target'), 1)
    return {target:nx.single_source_dijkstra_path_length(
                reverse,target,cutoff=horizon,weight='weight')
            for target in sorted(set(targets)) if target in reverse}


def relevant_action_slice(graph, actions, target, goal_mode: str = 'OBJECT_CONTROL'):
    """Conservative reverse dependency slice used only to accelerate discovery."""
    reverse_g = nx.DiGraph()
    reverse_g.add_nodes_from(graph.nodes)
    for u, v, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf':
            old = reverse_g.get_edge_data(v, u, {}).get('weight')
            if old is None or 0 < old:
                reverse_g.add_edge(v, u, weight=0, kind='MemberOf')
    for aid, a in actions.items():
        if goal_mode == 'OBJECT_CONTROL' and a.get('type') == 'KERBEROAST':
            continue
        src = a.get('actor', a.get('source')) if a.get('type') == 'ADD_MEMBER' else a.get('source')
        tgt = a.get('target')
        if src in graph and tgt in graph:
            old = reverse_g.get_edge_data(tgt, src, {}).get('weight')
            if old is None or 1 < old:
                reverse_g.add_edge(tgt, src, weight=1, kind='action', action_id=aid)
    if target not in reverse_g:
        return {}
    reachable = nx.descendants(reverse_g, target) | {target}
    relevant = {}
    for aid, a in actions.items():
        if goal_mode == 'OBJECT_CONTROL' and a.get('type') == 'KERBEROAST':
            continue
        src = a.get('actor', a.get('source')) if a.get('type') == 'ADD_MEMBER' else a.get('source')
        tgt = a.get('target')
        if tgt in reachable and src in reachable:
            relevant[aid] = a
    return relevant


def _one_exact_path(env, *, max_states, max_seconds, blocked_actions=frozenset(),
                    blocked_prefixes=(), clock=perf_counter):
    started=clock();initial=env.initial_state();queue=deque([(initial,tuple())]);seen={(initial,0)}
    expanded=0
    while queue:
        if expanded>=max_states:return None,'inconclusive','max_states',expanded
        if clock()-started>=max_seconds:return None,'inconclusive','max_seconds',expanded
        state,path=queue.popleft();expanded+=1
        if env.is_goal(state):return list(path),'found',None,expanded
        if len(path)>=env.max_steps:continue
        for action_id in env.get_available_actions(state):
            if clock()-started>=max_seconds:return None,'inconclusive','max_seconds',expanded
            if action_id in blocked_actions:continue
            next_path=path+(action_id,)
            if any(next_path==prefix for prefix in blocked_prefixes):continue
            next_state,_,terminated,truncated,info=env.transition(state,action_id,len(path))
            if info.get('reached_target'):return list(next_path),'found',None,expanded
            if terminated or truncated:continue
            # Prefix exclusions make the matched prefix part of search state.
            prefix_state=tuple(p for p in blocked_prefixes if p[:len(next_path)]==next_path)
            key=(next_state,len(next_path),prefix_state)
            if key not in seen:seen.add(key);queue.append((next_state,next_path))
    return None,'unreachable',None,expanded


def discover_alternative_paths(full_env, *, max_states: int, max_seconds: float,
                               min_paths_required: int = 2,
                               max_paths_to_collect: int = 3, clock=perf_counter):
    """Find a first exact path on a target slice, then search exclusions for alternatives."""
    if not 1<=min_paths_required<=max_paths_to_collect or max_states<1 or max_seconds<=0:
        raise ValueError('Discovery limits must be positive')
    started=clock();sliced=relevant_action_slice(full_env.G,full_env.actions_dict,full_env.target_node,
                                                 goal_mode=full_env.goal_mode)
    env=full_env.clone(actions_dict=sliced);paths=[];expanded=0;limit_reason=None
    attempts=[(frozenset(),tuple())]
    cursor=0
    while cursor<len(attempts) and len(paths)<max_paths_to_collect:
        remaining=max_seconds-(clock()-started)
        if remaining<=0:limit_reason='max_seconds';break
        if expanded>=max_states:limit_reason='max_states';break
        blocked,prefixes=attempts[cursor];cursor+=1
        path,status,reason,count=_one_exact_path(env,max_states=max_states-expanded,
            max_seconds=remaining,blocked_actions=blocked,blocked_prefixes=prefixes,clock=clock)
        expanded+=count
        if status=='inconclusive':limit_reason=reason;break
        if path is None:continue
        if path not in paths:
            paths.append(path)
            if len(paths)==1:
                attempts.extend((frozenset({action_id}),tuple()) for action_id in path)
                attempts.extend((frozenset(),(tuple(path[:index]),))
                                for index in range(1,len(path)+1))
    if len(paths)>=min_paths_required:
        complete=False  # Exclusion witnesses do not enumerate the full path space.
        reason=('resource_limit_after_minimum_paths' if limit_reason else
                'path_limit_reached' if len(paths)>=max_paths_to_collect else 'alternatives_verified')
        return {'status':'found','search_complete':complete,'termination_reason':reason,
            'limit_reason':limit_reason,'paths':paths,'expanded_states':expanded,
            'transitions':None,'horizon_cutoffs':None,'seconds':clock()-started,
            'slice_action_count':len(sliced),'full_action_count':len(full_env.actions_dict)}
    status='inconclusive' if limit_reason else ('found' if paths else 'unreachable')
    return {'status':status,'search_complete':limit_reason is None,
        'termination_reason':limit_reason or 'alternative_space_exhausted',
        'limit_reason':limit_reason,'paths':paths,'expanded_states':expanded,
        'transitions':None,'horizon_cutoffs':None,'seconds':clock()-started,
        'slice_action_count':len(sliced),'full_action_count':len(full_env.actions_dict)}


def scheduled_pairs(graph, actions, primary_targets, expanded_targets, *, seed: int,
                    max_pairs: int, min_distance: int = 2, max_distance: int = 10):
    """Deterministic schedule balancing tier, unseen entries and distance buckets."""
    sources={action.get('source') for action in actions.values()}
    entries=[node for node,data in graph.nodes(data=True)
             if data.get('type') in ('User','Computer') and node in sources
             and 'ADMIN' not in (data.get('name') or '').upper()
             and not node.endswith(('-500','-512'))]
    tier_targets={'primary':sorted(set(primary_targets)),'expanded':sorted(set(expanded_targets))}
    distances=lower_bound_action_distances(
        graph,actions,tier_targets['primary']+tier_targets['expanded'],horizon=max_distance)
    rows=[];prefilter=Counter();pairs_generated=0
    for tier,targets in tier_targets.items():
        for target in targets:
            for entry in entries:
                pairs_generated+=1
                distance=distances.get(target,{}).get(entry)
                if distance is None:prefilter['unrelated_or_over_horizon']+=1;continue
                if distance<min_distance:prefilter['lower_bound_below_minimum']+=1;continue
                rows.append((entry,target,tier,int(distance)))
    # Build each tier in entry rounds.  The first round surveys every reachable
    # entry once before any entry can dominate later rounds.  Sorting happens
    # once, avoiding a quadratic scan of the full candidate set.
    tier_schedules={}
    for tier in ('primary','expanded'):
        by_entry=defaultdict(list)
        for row in rows:
            if row[2]==tier:by_entry[row[0]].append(row)
        entry_order=sorted(by_entry,key=lambda entry:stable_digest(
            {'seed':seed,'tier':tier,'entry':entry}))
        for entry,entry_rows in by_entry.items():
            distance_queues=defaultdict(list)
            for row in entry_rows:distance_queues[row[3]].append(row)
            for distance,bucket in distance_queues.items():
                bucket.sort(key=lambda row:stable_digest(
                    {'seed':seed,'tier':tier,'entry':entry,'target':row[1]}))
                distance_queues[distance]=deque(bucket)
            distance_order=sorted(distance_queues)
            fair_rows=[]
            while distance_order:
                active_distances=[]
                for distance in distance_order:
                    if distance_queues[distance]:fair_rows.append(distance_queues[distance].popleft())
                    if distance_queues[distance]:active_distances.append(distance)
                distance_order=active_distances
            by_entry[entry]=deque(fair_rows)
        ordered=[]
        while entry_order:
            active=[]
            for entry in entry_order:
                if by_entry[entry]:ordered.append(by_entry[entry].popleft())
                if by_entry[entry]:active.append(entry)
            entry_order=active
        tier_schedules[tier]=deque(ordered)
    schedule=[];emitted=Counter();seen_entries=set();distance_counts=Counter();turn=0
    while len(schedule)<max_pairs and any(tier_schedules.values()):
        desired=('primary','expanded')[turn%2]
        tier=desired if tier_schedules[desired] else (
            'expanded' if tier_schedules['expanded'] else 'primary')
        chosen=tier_schedules[tier].popleft();schedule.append(chosen);seen_entries.add(chosen[0])
        distance_counts[chosen[3]]+=1;emitted[tier]+=1;emitted[f'target:{chosen[1]}']+=1
        turn+=1
    return schedule,{'prefilter':dict(prefilter),'scheduled_by_target_tier':{
        tier:emitted[tier] for tier in ('primary','expanded')},
        'pairs_generated':pairs_generated,
        'pairs_prefilter_rejected':sum(prefilter.values()),
        'scheduled_distance_buckets':{str(k):v for k,v in sorted(distance_counts.items())},
        'scheduled_unique_entries':len(seen_entries),
        'scheduled_target_count':sum(1 for key,value in emitted.items()
                                     if key.startswith('target:') and value>0)}


def replay_paths(env: AttackPathEnv, paths):
    records=[]
    for index, path in enumerate(paths):
        try:
            validation=replay(env.clone(), path)
            records.append({'path_index': index, 'action_steps': len(path),
                            'action_path': list(path), 'replay_success': validation['success'],
                            'replay_return': validation['total_reward'],
                            'termination_reason': validation['termination_reason'],
                            'error':None})
        except (KeyError,TypeError,ValueError) as error:
            records.append({'path_index': index, 'action_steps': len(path),
                            'action_path': list(path),'replay_success':False,
                            'replay_return':None,'termination_reason':'replay_error',
                            'error':str(error)})
    return records


def risk_stratum(actions, path):
    """Stratification only; these designed assumptions never alter discovery."""
    values=[]
    for action_id in path:
        try:
            params,_=resolve_action_security_parameters(actions[action_id], action_id=action_id)
        except ValueError:
            return 'unparameterized'
        values.append(params.detection_probability)
    mean=math.fsum(values)/len(values) if values else 0.0
    return 'low' if mean < .4 else 'medium' if mean < .7 else 'high'


def parameterize_protocol_risk(protocol, actions):
    """Attach a versioned, task-agnostic R3 risk contract to a locked split.

    Mapping is resolved only from action id/type/capability. Unknown actions are
    rejected instead of receiving a zero/default value. Values remain designed
    ordinal assumptions and are not presented as measured EDR probabilities.
    """
    action_ids=[]
    tasks=[]
    for split in ('train','development','test'):
        rows=protocol.get(split+'_tasks',[]);tasks.extend(rows)
        for task in rows:
            for path in task.get('paths',[]):action_ids.extend(path.get('action_path',[]))
    records={}
    for action_id in sorted(set(action_ids)):
        if action_id not in actions:raise ValueError('Protocol action missing from catalog: '+action_id)
        action=actions[action_id]
        if action.get('type')=='SESSION_CREDENTIAL_ACCESS' or action.get('capability')=='HasSession':
            params=ADSYNTH_ACTION_SECURITY_PARAMETERS['HasSession']
            record={'action_id':action_id,'source':action.get('source'),'target':action.get('target'),
                'action_type':action.get('type'),'capability':action.get('capability'),**params.to_dict(),
                'resolution_provenance':{'resolved_by':'type','matched_field':'type',
                    'canonical_type':'HasSession','fallback_used':False}}
        else:
            params,record=resolve_action_security_parameters(action,action_id=action_id)
        records[action_id]={**record,'failure_probability':1.0-params.success_probability,
            'profile_version':'adsynth-r3-action-risk-v1'}
    for task in tasks:
        task_action_ids={aid for path in task.get('paths',[]) for aid in path.get('action_path',[])}
        if task_action_ids-set(records):raise ValueError('Task contains an unparameterized action')
        path_means=[]
        for path in task.get('paths',[]):
            values=[records[aid]['detection_probability'] for aid in path.get('action_path',[])]
            if values:path_means.append(math.fsum(values)/len(values))
        mean=math.fsum(path_means)/len(path_means) if path_means else 0.0
        task['risk_stratum']='low' if mean<.4 else 'medium' if mean<.7 else 'high'
        task['risk_profile_version']='adsynth-r3-action-risk-v1'
        task['risk_parameter_status']='designed_ordinal_assumption'
    payload={'schema_version':'rladpath.adsynth-risk-contract.v1',
        'profile_version':'adsynth-r3-action-risk-v1','dataset_id':protocol.get('dataset_id'),
        'protocol_run_id':protocol.get('run_id'),'mapping_basis':'action_id/type/capability',
        'parameter_status':'designed_ordinal_assumption','calibrated':False,
        'modeled_risk_notice':'Ordinal modeled risk; not an observed enterprise EDR/SIEM probability.',
        'task_count':len(tasks),'parameterized_task_count':sum(
            all(aid in records for path in task.get('paths',[]) for aid in path.get('action_path',[]))
            for task in tasks),'action_count':len(records),'actions':records}
    payload['fingerprint']=stable_digest(payload)
    protocol['risk_contract']={'schema_version':payload['schema_version'],
        'profile_version':payload['profile_version'],'fingerprint':payload['fingerprint'],
        'parameter_status':payload['parameter_status'],'calibrated':False}
    return payload


def tier_for_steps(steps: int):
    if steps == 2:return 'tier_1'
    if 3 <= steps <= 4:return 'tier_2'
    if 5 <= steps <= 10:return 'tier_3'
    raise ValueError('Task action length is outside the locked 2..10 protocol')


def qualify_task(graph, actions, *, dataset_id: str, entry: str, target: str,
                 horizon: int, search_result, min_action_steps: int = 2,
                 min_paths: int = 2, target_tier: str | None = None,
                 estimated_action_distance: int | None = None):
    if entry not in graph or target not in graph:
        return None, 'missing_endpoint'
    if search_result['status'] == 'inconclusive':return None, 'inconclusive'
    unique=[]
    for path in search_result['paths']:
        if path not in unique:unique.append(path)
    if not unique:return None, 'no_path'
    shortest=min(map(len,unique))
    if shortest < min_action_steps:return None, 'one_action_or_too_short'
    if shortest > horizon:return None, 'path_too_long'
    env=AttackPathEnv(graph,actions,entry,target,horizon,'OBJECT_CONTROL',
                      action_model_version='a3-capabilities-v2')
    records=replay_paths(env,unique)
    if not all(row['replay_success'] for row in records):return None, 'replay_failed'
    if len(records)<min_paths:return None, 'insufficient_alternative_paths'
    action_ids={aid for path in unique for aid in path}
    if action_ids-set(actions):return None, 'missing_action'
    task_key={'dataset_id':dataset_id,'entry':entry,'target':target,
              'goal_mode':'OBJECT_CONTROL','horizon':horizon}
    maximum=max(map(len,unique)); shortest_path=min(unique,key=lambda p:(len(p),p))
    return {
        'task_id':'adsynth_'+stable_digest(task_key)[:16], 'entry':entry, 'target':target,
        'entry_name':graph.nodes[entry].get('name',entry),
        'entry_type':graph.nodes[entry].get('type','Unknown'),
        'target_name':graph.nodes[target].get('name',target),
        'target_type':graph.nodes[target].get('type','Unknown'),
        'target_tier':target_tier,'estimated_action_distance':estimated_action_distance,
        'goal_mode':'OBJECT_CONTROL','horizon':horizon,'path_count':len(records),
        'declared_min_action_steps':min_action_steps,
        'shortest_action_steps':shortest,'max_action_steps':maximum,
        'tier':tier_for_steps(shortest),'risk_stratum':risk_stratum(actions,shortest_path),
        'paths':records,'replay_verified':True,
        'search':{key:search_result[key] for key in ('status','search_complete','termination_reason',
                                                     'limit_reason',
                                                     'expanded_states','transitions',
                                                     'horizon_cutoffs','seconds')},
    }, None


def split_protocol_by_entry(tasks, *, train_tasks: int = 8, development_tasks: int = 4,
                            test_tasks: int = 4, seed: int):
    """Return an exact entry-disjoint 8/4/4-style split when it is feasible.

    One task is selected per entry.  This is deliberately conservative: the
    same principal can never leak topology-specific experience across splits.
    """
    required=train_tasks+development_tasks+test_tasks
    if min(train_tasks,development_tasks,test_tasks)<1:
        raise ValueError('Every protocol split must contain at least one task')
    unique_pairs={}
    for task in tasks:
        key=(task['entry'],task['target'])
        current=unique_pairs.get(key)
        if current is None or task['task_id']<current['task_id']:
            unique_pairs[key]=task
    grouped=defaultdict(list)
    for task in unique_pairs.values():grouped[task['entry']].append(task)
    representatives=[]
    for entry,rows in grouped.items():
        rows.sort(key=lambda row:(row.get('shortest_action_steps',0)<3,
                                  row.get('target',''),row['task_id']))
        representatives.append(rows[0])
    representatives.sort(key=lambda row:(row.get('shortest_action_steps',0)<3,
        stable_digest({'seed':seed,'entry':row['entry'],'target':row['target']})))
    if len(representatives)<required:
        return {'train':[],'development':[],'test':[]}, {
            'status':'insufficient_tasks','entry_disjoint':True,
            'required_tasks':required,'qualified_unique_entries':len(representatives),
            'shortage':required-len(representatives)}
    selected=representatives[:required]
    capacities={'train':train_tasks,'development':development_tasks,'test':test_tasks}
    result={name:[] for name in capacities};target_counts={name:Counter() for name in capacities}
    # Rare targets first, then greedily put each entry where that target is least represented.
    frequencies=Counter(row['target'] for row in selected)
    selected.sort(key=lambda row:(frequencies[row['target']],stable_digest(
        {'seed':seed,'task_id':row['task_id']})))
    for row in selected:
        choices=[name for name,capacity in capacities.items() if len(result[name])<capacity]
        split=min(choices,key=lambda name:(target_counts[name][row['target']],
            len(result[name])/capacities[name],stable_digest({'seed':seed,'split':name,
                                                               'task_id':row['task_id']})))
        copied=dict(row);copied['split']=split;result[split].append(copied)
        target_counts[split][row['target']]+=1
    entries={name:{row['entry'] for row in rows} for name,rows in result.items()}
    disjoint=not (entries['train']&entries['development'] or entries['train']&entries['test']
                  or entries['development']&entries['test'])
    exact=all(len(result[name])==capacities[name] for name in capacities)
    pairs=[(row['entry'],row['target']) for rows in result.values() for row in rows]
    info={'status':'completed' if exact and disjoint and len(set(pairs))==required else 'insufficient_tasks',
          'entry_disjoint':disjoint,'exact_pair_unique':len(set(pairs))==required,
          'required_tasks':required,'qualified_unique_entries':len(representatives),'shortage':0,
          'counts':{name:len(rows) for name,rows in result.items()},
          'target_disjoint':not (set(target_counts['train'])&set(target_counts['development']) or
                                 set(target_counts['train'])&set(target_counts['test']) or
                                 set(target_counts['development'])&set(target_counts['test'])),
          'targets_by_split':{name:sorted(counter) for name,counter in target_counts.items()}}
    return result,info


def split_by_entry(tasks, *, max_development_tasks: int, min_holdout_tasks: int,
                   seed: int):
    """Entry-disjoint deterministic split with stratified greedy development selection."""
    grouped=defaultdict(list)
    for task in tasks:grouped[task['entry']].append(task)
    groups=[]
    for entry,rows in grouped.items():
        rows=sorted(rows,key=lambda row:row['task_id'])
        signature=Counter((row['target_type'],row['tier'],row['risk_stratum']) for row in rows)
        tie=stable_digest({'seed':seed,'entry':entry})
        groups.append({'entry':entry,'rows':rows,'signature':signature,'tie':tie})
    groups.sort(key=lambda group:(group['tie'],group['entry']))
    total=len(tasks); development=[]; remaining=list(groups); dev_signature=Counter()
    while remaining:
        candidates=[]
        for group in remaining:
            new_count=len(development)+len(group['rows'])
            if new_count>max_development_tasks or total-new_count<min_holdout_tasks:continue
            new_signature=dev_signature+group['signature']
            diversity=len(new_signature)
            candidates.append((-diversity,abs(max_development_tasks-new_count),group['tie'],group))
        if not candidates:break
        group=min(candidates)[-1]
        development.extend(group['rows']);dev_signature+=group['signature'];remaining.remove(group)
        if len(development)==max_development_tasks:break
    holdout=[row for group in remaining for row in group['rows']]
    if not development or len(holdout)<min_holdout_tasks:
        return [], [], {'status':'insufficient_tasks','entry_disjoint':True}
    dev_entries={row['entry'] for row in development};hold_entries={row['entry'] for row in holdout}
    if dev_entries & hold_entries:raise AssertionError('Entry leakage in discovery split')
    development=sorted(development,key=lambda row:row['task_id'])
    holdout=sorted(holdout,key=lambda row:row['task_id'])
    for row in development:row['split']='development'
    for row in holdout:row['split']='holdout'
    def strata(rows):return dict(sorted(Counter((r['target_type'],r['tier'],r['risk_stratum']) for r in rows).items(),key=str))
    return development,holdout,{'status':'completed','entry_disjoint':True,
        'development_entries':sorted(dev_entries),'holdout_entries':sorted(hold_entries),
        'development_strata':{str(k):v for k,v in strata(development).items()},
        'holdout_strata':{str(k):v for k,v in strata(holdout).items()}}


def select_candidates(tasks, *, limit: int, preferred_min_action_steps: int, seed: int):
    """Bound output while retaining entry diversity and preferring longer tasks."""
    if limit < 1:
        raise ValueError('Candidate limit must be positive')
    grouped=defaultdict(list)
    for task in tasks:
        grouped[task['entry']].append(task)
    for rows in grouped.values():
        rows.sort(key=lambda row:(row['shortest_action_steps'] < preferred_min_action_steps,
                                  row['target_type'],row['risk_stratum'],row['task_id']))
    entries=sorted(grouped,key=lambda entry:stable_digest({'seed':seed,'entry':entry}))
    selected=[]
    while entries and len(selected)<limit:
        active=[]
        for entry in entries:
            if grouped[entry]:
                selected.append(grouped[entry].pop(0));active.append(entry)
                if len(selected)>=limit:break
        entries=active
    return selected


def fingerprint_inventory(dataset_dir: Path, manifest_path: Path):
    files={path.name:hashlib.sha256(path.read_bytes()).hexdigest()
           for path in sorted(Path(dataset_dir).glob('*.json')) if path.name!='manifest.json'}
    return {'dataset_sha256':stable_digest(files),
            'normalized_artifact_sha256':hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
            'json_sha256':files}
