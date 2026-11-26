"""Analyze one v4 task with a shared grounded environment and frozen C5 inputs."""
from rladpath.env.goal_a_v3 import baselines, choke, exact, training
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
from rladpath.training.grounded_telemetry_v2 import q_sha256
import hashlib
from pathlib import Path
from .mdp import build_task, build_research_task, make_env, remove_edges
from .model import MODEL_VERSION


def _plain(result):
    return {k:v for k,v in result.items() if k not in ('choose','stats')}


def model_source_digest():
    digest=hashlib.sha256()
    for path in sorted(Path(__file__).resolve().parent.glob('*.py')):
        digest.update(path.name.encode('utf8')+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def analyze(facts,entry,target,*,manifest_seed,q_seed,hp,episodes,cap=8,choke_budget=3,progress=lambda stage:None):
    progress('topology')
    task=build_task(facts,entry,target,manifest_seed,cap=cap)
    return _analyze_task(facts,entry,target,task,manifest_seed,q_seed,hp,episodes,choke_budget,progress)


def analyze_research(facts,entry,target,*,dataset_sha256,profile,manifest_seed,q_seed,hp,episodes,choke_budget=3,progress=lambda stage:None):
    progress('topology')
    task=build_research_task(facts,entry,target,dataset_sha256=dataset_sha256,profile=profile,manifest_seed=manifest_seed)
    result=_analyze_task(facts,entry,target,task,manifest_seed,q_seed,hp,episodes,choke_budget,progress)
    result.update(dataset_sha256=dataset_sha256,profile=profile,profile_sha256=task['profile_sha256'],
                  model_sha256=model_source_digest(),horizon_sha256=hashlib.sha256(b'fixed-horizon:8').hexdigest(),
                  slice_claim='REGISTERED_EXPERIMENT_SLICE',value_equivalence_claimed=False)
    return result


def _analyze_task(facts,entry,target,task,manifest_seed,q_seed,hp,episodes,choke_budget,progress):
    if task['status']!='valid':
        return {'status':task['status'],'model_version':MODEL_VERSION,'task':task}
    env=make_env(facts,entry,target,task); horizon=task['horizon']
    progress('exact_dp')
    dp=exact.solve(env);path=baselines.shortest_path(env)
    if path is None:raise RuntimeError('bounded witness exists but Dijkstra has no path')
    def dijkstra(state):
        if state.failed_actions:return None
        index=horizon-state.ad_state.remaining_steps
        return path[index] if index<len(path) else None
    greedy=baselines.Greedy(env)
    progress('training')
    table,telemetry=training.train(env,q_seed,hp,episodes)
    view=training.TrainView(env)
    def q_policy(state):
        legal=view.legal_actions(state)
        if not legal:return None
        row=table.get(env.decision_key(state),{})
        return min(legal,key=lambda a:(-row.get(a,0.0),a))
    policies={'dp':dp['choose'],'dijkstra':dijkstra,'greedy':greedy,'q':q_policy}
    progress('evaluation')
    metrics={name:_plain(exact.evaluate(env,policy)) for name,policy in policies.items()}
    if metrics['q']['return']>dp['value']+1e-9:raise RuntimeError('Q policy exceeds exact DP')
    dp_occ=choke.exact_policy_occupancy(env,dp['choose'])['edge_attempt_occupancy']
    progress('remediation')
    remediation={}
    for name,policy in policies.items():
        occupancy=choke.exact_policy_occupancy(env,policy)['edge_attempt_occupancy']
        selected,padding=choke.rank_edges(env,occupancy,choke_budget)
        after=remove_edges(env,selected)
        post=_plain(exact.solve(after))
        distance,_=bounded_shortest_distance(after.base_env,horizon)
        remediation[name]={'removed':list(selected),'padding':padding,'delta_V':dp['value']-post['value'],
          'delta_P_goal':metrics['dp']['p_goal']-post['p_goal'],
          'delta_P_detected':post['p_detected']-metrics['dp']['p_detected'],
          'bounded_reachable':distance is not None,
          'alternative_edge_coverage':choke.alternative_edge_coverage(env,dp_occ,selected)}
    return {'status':'complete','model_version':MODEL_VERSION,'d_star':task['d_star'],'horizon':horizon,
      'witness':task['witness'],'full_witness_replay':True,'slice_certificate':task['slice_certificate'],
      'actions':{a:dict(v) for a,v in env.actions_dict.items()},'dijkstra_path':path,
      'manifest_sha256':task['manifest']['sha256'],'q_sha256':q_sha256(table),'metrics':metrics,
      'remediation':remediation,'q_seed':q_seed,'manifest_seed':manifest_seed,'episodes':episodes,
      'termination_counts':telemetry.get('episode_end_reasons',{}),'a3_used':False}
