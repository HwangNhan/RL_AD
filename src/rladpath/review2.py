"""Read-only research artifacts composed from production semantics and bounded search."""
import hashlib,json
from pathlib import Path
from rladpath.actions.evidence import action_evidence
from rladpath.planning import plan,survey
from rladpath.security import rank_choke_points,analysis_scope


def explain_actions(env, *, directory=None, manifest=None, inventory=None):
    locations={};manifest=manifest or {}
    if directory:
        for path in sorted(Path(directory).glob('*.json')):
            document=json.loads(path.read_text(encoding='utf-8-sig'))
            for index,obj in enumerate(document.get('data',[])):
                locations.setdefault(obj['ObjectIdentifier'],[]).append({'file':path.name,'record_index':index,
                    'member':(inventory or {}).get(path.name,{}).get('member',path.name),
                    'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    rows=[]
    for aid,a in sorted(env.actions_dict.items()):
        evidence=action_evidence(env.G,a,env.initial_state())
        node=lambda sid:{'id':sid,'name':env.G.nodes[sid].get('name',sid),'type':env.G.nodes[sid].get('type')}
        kind=a['type'];unsupported='Operational exploit success and measured detection probability'
        if kind=='ADD_MEMBER':unsupported+='; membership is not object control'
        if kind=='KERBEROAST' and env.is_a3:unsupported+='; TGS is not credential recovery, cracking or account control'
        rows.append({'action_id':aid,'action_type':kind,'source':node(a['source']),'target':node(a['target']),
            'actor':a.get('actor',a['source']),'capability':a['capability'],
            'observed_evidence':evidence['observed_evidence'],'preconditions':evidence['prerequisites'],
            'effects':evidence['effect'],'membership_witness':evidence['membership_witness'],
            'dependency':evidence['permission_dependency'],'modeling_assumptions':evidence['assumption'],
            'unsupported_inference':unsupported,'snapshot_sources':locations.get(a['target'],[]),
            'snapshot_time':manifest.get('collection',{}).get('utc_completed'),
            'action_time':None,'event_evidence':None,'transcript_evidence':None,
            'result':'conditional modeled effect; no action executed by this tool',
            'evidence_status':'snapshot_prerequisites_only','success_probability':None,'detection_probability':None,
            'collection_limitations':manifest.get('collection',{}),'audit_limitations':'No event/transcript correlation in this snapshot-only artifact; absence is not negative evidence',
            'goal_modes':['MEMBERSHIP_REACHED'] if kind=='ADD_MEMBER' else ['TGS_ACQUIRED','TICKET_OBTAINED'] if kind=='KERBEROAST' and env.is_a3 else ['OBJECT_CONTROL']})
    return rows


def survey_task(env, *, max_states=2000,max_seconds=1,max_paths=25):
    bfs=plan(env,'bfs',max_states=max_states,max_seconds=max_seconds)
    dijkstra=plan(env,'dijkstra',max_states=max_states,max_seconds=max_seconds)
    sampled=survey(env,max_states,max_seconds,max_paths)
    paths=sampled['paths'];ranking=rank_choke_points(env,paths)
    choices=len(env.get_available_actions(env.initial_state()))
    lengths={len(p) for p in paths}
    if bfs['status']=='inconclusive' or sampled['status']=='inconclusive':classification='inconclusive'
    elif bfs['reachable'] is False:classification='unreachable'
    elif choices>=2 and (len(lengths)>1 or sampled.get('dead_end_observations') or sampled.get('budget_cutoff_observations')):
        classification='learning_candidate'
    else:classification='validation_only'
    return {'scope':analysis_scope(env),'initial_legal_action_count':choices,'bfs':bfs,'dijkstra':dijkstra,
            'survey':sampled,'survey_status':sampled['status'],'classification':classification,
            'unique_successful_paths':len(paths),'alternative_path_count':max(0,len(paths)-1),
            'shared_dependencies':[r for r in ranking['ranking'] if r['kind']=='permission'],
            'selection_reason':'Bounded deterministic action-derived tasks; no Q-learning result used',
            'resource_limits':{'max_states':max_states,'max_seconds_per_search':max_seconds,'max_paths':max_paths},
            'global_completeness':False}


def evaluate_candidates(env, paths, *, limit=3,max_states=2000,max_seconds=1):
    """Same ranking/intervention/planner for every method; does not consult Q-values/rewards."""
    from rladpath.security import remediate
    from rladpath.planning import replay
    from rladpath.actions.evidence import action_dependency
    ranking=rank_choke_points(env,paths);rows=[];seen=set()
    for candidate in ranking['ranking']:
        if not candidate['remediable']:continue
        dependency=candidate.get('permission') or candidate.get('edge')
        if not dependency and candidate.get('action'):
            action=candidate['action'];dependency=action_dependency(action) or {'property_target':action['target'],'type':action['type']}
        identity=json.dumps(dependency,sort_keys=True)
        if identity in seen:continue
        seen.add(identity)
        graph,actions=remediate(env.G,candidate);changed=env.clone(graph,actions)
        after=plan(changed,max_states=max_states,max_seconds=max_seconds);survived=0
        for path in ranking['validated_paths']:
            try:survived+=bool(replay(changed,path)['success'])
            except ValueError:pass
        if after['reachable'] is True:after['replay']=replay(changed,after['path'])
        classification = (
            'confirmed_within_scope' if after['reachable'] is False
            else 'alternative_path_found' if after['reachable'] is True
            else 'inconclusive_resource_limit' if after['status'] == 'inconclusive'
            else 'not_remediable'
        )
        total_unique = ranking['unique_paths']
        coverage = ((total_unique - survived) / total_unique) if total_unique > 0 else 0.0
        rows.append({'candidate':candidate,'dependency':dependency,'scope':analysis_scope(env),
            'sampled_unique_paths':total_unique,'old_paths_survived':survived,
            'old_paths_invalidated':total_unique-survived,'path_coverage':round(coverage, 4),
            'classification':classification,'after':after,
            'alternative_path':after['path'],'blocked_within_horizon':after['reachable'] is False,
            'cost_delta':(after.get('score',{}).get('total_cost',0) - candidate.get('baseline_cost',0)) if after['reachable'] else None,
            'residual_risk': 1.0 if after['reachable'] else 0.0,
            'intervention_cost':None,'global_cut':False,'simulation_only':True})
        if len(rows)>=limit:break
    return rows
