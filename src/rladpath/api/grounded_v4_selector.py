"""Deterministic topology-only selector for the V4 upload workflow.

This orchestration module is deliberately outside ``env.goal_a_v4``: upload
task selection must not alter the source digest of the locked research model.
It never reads Q tables, rewards, DP values, or prior run outcomes.
"""
from collections import Counter

from rladpath.env.goal_a_v3.model import SpaceExplosion, entry_problem, target_problem
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice
from rladpath.env.goal_a_v4.task_profiles import (
    ACL_PROFILE, FULL_PROFILE, GPO_PROFILE, KERBEROS_PROFILE, MIXED_PROFILE,
    apply_profile, validate_witness,
)

SELECTOR_VERSION='goal-a-v4-topology-selector-v1'
# Version of the per-pair survey payload. The task choice (recommended / representatives / candidates) is unchanged and keeps
# SELECTOR_VERSION; this only identifies the presentation schema (per-pair rows, separate not-surveyed count).
SURVEY_SCHEMA='goal-a-v4-pair-survey-v2'
PROFILE_ORDER=(ACL_PROFILE,KERBEROS_PROFILE,GPO_PROFILE,MIXED_PROFILE,FULL_PROFILE)
_GPO={'CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST'}
# Pair statuses. 'no_path_within_horizon' only means the bounded search finished without a witness of length <= H; it is
# not a claim of structural unreachability, and no status means the environment is secure.
REACHABLE='reachable';NO_PATH='no_path_within_horizon';GOAL_SATISFIED='goal_already_satisfied';INCONCLUSIVE='inconclusive'
PAIR_STATUSES=(REACHABLE,NO_PATH,GOAL_SATISFIED,INCONCLUSIVE)


def _domain(sid):
    return sid.rsplit('-',1)[0] if isinstance(sid,str) and '-' in sid else None


def _features(actions):
    kinds={a.get('type') for a in actions}
    features=[]
    if 'KERBEROAST' in kinds:features.append('KERBEROAST')
    if kinds&_GPO:features.append('GPO')
    if kinds-(_GPO|{'KERBEROAST',None,'STOP','VOLUNTARY_STOP'}):features.append('ACL')
    return features


def survey(facts,*,max_pairs=10000,max_states=50000,representatives_per_profile=3):
    """Survey every same-domain candidate pair up to a deterministic hard cap."""
    if max_pairs<1 or max_states<1 or representatives_per_profile<1:raise ValueError('invalid selector budget')
    entries=sorted(x for x in facts.base.types if not entry_problem(facts.base,x))
    targets=sorted(x for x in facts.base.types if not target_problem(facts.base,x))
    pairs=[(entry,target) for target in targets for entry in entries if _domain(entry)==_domain(target)]
    total=len(pairs);visited=0;reachable=0;no_path=0;inconclusive=0;goal_at_start=0
    by_profile={profile:[] for profile in PROFILE_ORDER}
    names=facts.base.names;pair_rows=[]
    def pair(entry,target,status,reason,*,d_star=None,searched=None,actions=()):
        pair_rows.append({'entry':entry,'entryName':names.get(entry) or entry,'target':target,'targetName':names.get(target) or target,
          'status':status,'horizon':8,'dStar':d_star,'searchedStates':searched,
          'actionTypes':[a.get('type') for a in actions],'features':_features(actions) if actions else [],'reasonCode':reason})
    for entry,target in pairs[:max_pairs]:
        visited+=1
        try:sliced,_=build_goal_slice(facts,entry,target,8)
        except (SpaceExplosion,RuntimeError,ValueError):
            inconclusive+=1;pair(entry,target,INCONCLUSIVE,'slice_build_failed');continue
        try:full_witness,full_searched=shortest_witness(sliced,8,max_states=max_states)
        except SpaceExplosion:
            inconclusive+=1;pair(entry,target,INCONCLUSIVE,'state_limit_exceeded',searched=max_states);continue
        if full_witness is None:
            no_path+=1;pair(entry,target,NO_PATH,'search_completed_without_witness',searched=full_searched);continue
        if len(full_witness)==0:
            goal_at_start+=1;pair(entry,target,GOAL_SATISFIED,'goal_holds_in_initial_state',d_star=0,searched=full_searched);continue
        reachable+=1
        full_actions=[sliced.actions_dict[a] for a in full_witness]
        pair(entry,target,REACHABLE,'witness_found',d_star=len(full_witness),searched=full_searched,actions=full_actions)
        def add(profile,witness,searched,actions):
            if len(by_profile[profile])>=representatives_per_profile:return
            by_profile[profile].append({'entry':entry,'entryName':facts.base.names.get(entry) or entry,
              'target':target,'targetName':facts.base.names.get(target) or target,
              'profile':profile,'dStar':len(witness),'witness':list(witness),
              'actionTypes':[a.get('type') for a in actions],'features':_features(actions),'searchedStates':searched,
              'reason':f"Đường V4 {profile} dài {len(witness)} bước; được chọn chỉ từ topology, không đọc Q/DP."})
        add(FULL_PROFILE,full_witness,full_searched,full_actions)
        if len(_features(full_actions))>=2:add(MIXED_PROFILE,full_witness,full_searched,full_actions)
        for profile in (ACL_PROFILE,KERBEROS_PROFILE,GPO_PROFILE):
            if len(by_profile[profile])>=representatives_per_profile:continue
            base=apply_profile(sliced,profile)
            try:witness,searched=shortest_witness(base,8,max_states=max_states)
            except SpaceExplosion:continue
            if not witness:continue
            actions=[base.actions_dict[a] for a in witness]
            if validate_witness(profile,actions,entry=entry,target=target):add(profile,witness,searched,actions)
    for rows in by_profile.values():rows.sort(key=lambda r:(r['dStar'],-len(r['features']),r['entry'],r['target']))
    representatives=[rows[0] for profile in PROFILE_ORDER if (rows:=by_profile[profile])]
    priority={MIXED_PROFILE:0,GPO_PROFILE:1,KERBEROS_PROFILE:2,ACL_PROFILE:3,FULL_PROFILE:4}
    recommended=min(representatives,key=lambda r:(priority[r['profile']],r['dStar'],r['entry'],r['target']),default=None)
    counts=Counter(row['profile'] for profile_rows in by_profile.values() for row in profile_rows)
    status_counts={status:0 for status in PAIR_STATUSES};status_counts.update(Counter(row['status'] for row in pair_rows))
    return {'selectorVersion':SELECTOR_VERSION,'surveySchema':SURVEY_SCHEMA,'usesQTableOrOutcomes':False,'horizon':8,
      'summary':{'entries':len(entries),'targets':len(targets),'sameDomainPairs':total,'eligiblePairs':total,'visitedPairs':visited,
        'reachablePairs':reachable,'noPathPairs':no_path,'goalAtStartPairs':goal_at_start,
        # inconclusive = surveyed but not concluded; pairs beyond max_pairs are counted separately as not surveyed
        'inconclusivePairs':inconclusive,'notSurveyedPairs':total-visited,'coverageComplete':visited==total,
        'statusCounts':status_counts,'limits':{'maxPairs':max_pairs,'maxStates':max_states,'horizon':8},
        'representativesByProfile':dict(sorted(counts.items()))},
      'recommended':recommended,'representatives':representatives,
      'candidates':[row for profile in PROFILE_ORDER for row in by_profile[profile]],
      'pairs':pair_rows}
