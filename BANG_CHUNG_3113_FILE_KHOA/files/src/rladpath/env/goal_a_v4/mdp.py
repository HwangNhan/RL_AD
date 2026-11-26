"""Bounded v4 topology and shared grounded decision environment."""
from collections import deque

from rladpath.env.goal_a_v3.adapter import build_v3_manifest, v3_edge_key
from rladpath.env.goal_a_v3.model import MAX_UNIVERSE_STATES, STOP_ACTION_ID, SpaceExplosion, V3GroundedEnv, universe
from .model import MODEL_VERSION, V4Base
from .slice import build_goal_slice, replay_full_witness
from .task_profiles import FULL_PROFILE, PROFILE_VERSION, TaskIdentity, apply_profile, profile_digest


def shortest_witness(base, horizon, *, max_states=MAX_UNIVERSE_STATES):
    if not 0 <= horizon or not 1 <= max_states <= MAX_UNIVERSE_STATES:
        raise ValueError('invalid horizon or state limit')
    initial=base.initial_state()
    if base.is_goal(initial):return (),1
    queue=deque([(initial,())]);seen={initial.key()}
    while queue:
        state,path=queue.popleft()
        if len(path)>=horizon:continue
        actions=base.get_available_actions(state)
        for action in sorted(actions,key=lambda a:v3_edge_key(a,base.actions_dict[a])):
            successor=base.successor(state,action);new_path=path+(action,)
            if base.is_goal(successor):return new_path,len(seen)
            key=successor.key()
            if key not in seen:
                seen.add(key)
                if len(seen)>max_states:raise SpaceExplosion(f'v4 d* state limit exceeded: {len(seen)}')
                queue.append((successor,new_path))
    return None,len(seen)


def build_task(facts,entry,target,manifest_seed,*,cap=8):
    probe,certificate=build_goal_slice(facts,entry,target,cap)
    witness,searched=shortest_witness(probe,cap)
    if witness is None:
        return {'status':'no_path_within_horizon','horizon_limit':cap,'searched_states':searched,'slice_certificate':certificate}
    replay_full_witness(facts,entry,target,cap,witness)
    if not witness:return {'status':'goal_at_start','d_star':0,'witness':[],'slice_certificate':certificate}
    horizon=len(witness)+1
    base,_=build_goal_slice(facts,entry,target,horizon)
    actions,states=universe(base,horizon)
    manifest=build_v3_manifest(actions,manifest_seed,scope={'model':MODEL_VERSION})
    return {'status':'valid','d_star':len(witness),'horizon':horizon,'witness':list(witness),
            'searched_states':searched,'universe_states':states,'slice_certificate':certificate,'actions':actions,'manifest':manifest}


class V4GroundedEnv(V3GroundedEnv):
    def __init__(self,facts,entry,target,horizon,manifest,actions,*,removed=frozenset(),profile=FULL_PROFILE):
        super().__init__(facts.base,entry,target,horizon,manifest,actions,removed=removed,sliced=False)
        self.v4_facts=facts
        sliced,_=build_goal_slice(facts,entry,target,horizon,removed=removed)
        self.base_env=apply_profile(sliced,profile)
        self.profile=profile
        self.base_env.actions_dict.update(actions)


def make_env(facts,entry,target,task,removed=frozenset()):
    return V4GroundedEnv(facts,entry,target,task['horizon'],task['manifest'],task['actions'],removed=removed,
                         profile=task.get('profile',FULL_PROFILE))


def remove_edges(env,removed):
    removed=frozenset(removed)
    if STOP_ACTION_ID in removed:raise ValueError('STOP is not a remediation edge')
    if not removed.issubset(env.actions_dict):raise ValueError('unknown remediation edge')
    return V4GroundedEnv(env.v4_facts,env.entry_node,env.target_node,env.max_steps,
                         env.manifest,env.actions_dict,removed=removed|env.base_env.removed,profile=env.profile)


def build_research_task(facts,entry,target,*,dataset_sha256,profile,manifest_seed):
    identity=TaskIdentity(dataset_sha256,MODEL_VERSION,PROFILE_VERSION,profile,entry,target,8,manifest_seed)
    sliced,certificate=build_goal_slice(facts,entry,target,8)
    probe=apply_profile(sliced,profile)
    witness,searched=shortest_witness(probe,8)
    if witness is None:
        return {'status':'no_path_within_horizon','horizon':8,'searched_states':searched,
                'profile':profile,'profile_sha256':profile_digest(identity),'slice_certificate':certificate}
    replay_full_witness(facts,entry,target,8,witness)
    if not witness:return {'status':'goal_at_start','profile':profile,'horizon':8,'profile_sha256':profile_digest(identity)}
    actions,states=universe(probe,8)
    scope={'model':MODEL_VERSION,'profile':profile,'profile_sha256':profile_digest(identity),'dataset_sha256':dataset_sha256,'horizon':8}
    manifest=build_v3_manifest(actions,manifest_seed,scope=scope)
    return {'status':'valid','d_star':len(witness),'horizon':8,'witness':list(witness),'searched_states':searched,
            'universe_states':states,'slice_certificate':certificate,'actions':actions,'manifest':manifest,
            'profile':profile,'profile_sha256':profile_digest(identity),'dataset_sha256':dataset_sha256,
            'profile_version':PROFILE_VERSION,'model_version':MODEL_VERSION}
