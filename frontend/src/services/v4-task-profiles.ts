/** Task profiles for Goal A V4 task selection (GET …/datasets/{id}/task-profiles, contract goal-a-v4-task-profile-v1).
 *  Topology only: no Q table, reward, probability or run outcome. Presentation of the survey; it never changes a pair's
 *  status or the selector's recommended task. No dataset name or SID is special-cased anywhere in this module. */
export type Purpose='policy_comparison'|'choke_analysis'|'simple_demonstration'
export type ProfileAction={id:string;type?:string|null;source?:string|null;target?:string|null}
export type TaskProfile={entry:string;entryName?:string|null;target:string;targetName?:string|null
  status:'reachable'|'profile_unavailable'|'not_profiled'|'no_path_within_horizon'|'goal_already_satisfied';reason?:string
  horizon?:number;dStar?:number;modeledActions?:number;routeCount?:number;actionRouteCount?:number;countsAreLowerBounds?:boolean
  decisionPoints?:number;bypassRoutes?:number;routeActions?:number;sharedActions?:ProfileAction[];actionTypes?:string[]
  techniqueFamilies?:string[];complexity?:'Simple'|'Branched'|'Multi-technique';purposes?:Purpose[];reasons?:string[]
  witness?:ProfileAction[];intermediateOf?:string[];selectorProfiles?:string[]
  /** Scenario label from dataset/fixture metadata only. The backend never invents one; absent means no label. */
  scenario?:'policy comparison'|'choke and bypass'}
/** The selector's recommended task as the API returns it with the profiles (unchanged selector output). */
export type RecommendedTask={entry:string;entryName:string;target:string;targetName:string;profile:string;dStar:number
  witness:string[];actionTypes:string[];features:string[];reason:string}
/** Selector v2 (goal-a-v4-topology-selector-v2): ranking by pre-training topology features, bound to the resource gate. */
export const SELECTOR_V2='goal-a-v4-topology-selector-v2'
export const RESOURCE_OK='RESOURCE_OK'
export const RESOURCE_EXCEEDED='RESOURCE_LIMIT_EXCEEDED'
export type ResourceEstimate={status:string;stage?:string|null;observedStates?:number|null;observedStatesLowerBound?:number|null
  observedActions?:number|null;stateLimit?:number|null;actionLimit?:number|null;exact?:boolean|null}
export type RecTask={entry:string;entryName?:string|null;target:string;targetName?:string|null;selectorProfile:string
  lexicographicRank:number;features:Record<string,unknown>&{dStar:number};recommendationReasons:string[];resourceStatus:string
  resourceEstimate?:ResourceEstimate|null;reason?:string;stage?:string}
export type Recommendation={selectorContract:string;resourceGateContract:string;budgetVersion:string;datasetSha256:string
  status:'RECOMMENDED'|'NO_RECOMMENDABLE_TASK';recommendedTask:RecTask|null;alternatives:RecTask[];rejected:RecTask[]
  candidates:number;gateChecks:number}
export type TaskProfiles={profileContract:string;datasetSha256:string;horizon:number;usesQTableOrOutcomes:false
  recommended?:RecommendedTask|null;recommendation?:Recommendation
  profiles:TaskProfile[];ranking:{entry:string;target:string}[]
  summary:{reachablePairs:number;profiled:number;unavailable:number;notProfiled:number;complete:boolean;seconds?:number}}

export const PURPOSE_LABEL:Record<Purpose,string>={policy_comparison:'Policy comparison recommended',
  choke_analysis:'Structural verification incomplete',simple_demonstration:'Simple demonstration'}
export const NOT_TRAINABLE='Not trainable'
export const SINGLE_ROUTE_WARNING='This task has only one meaningful action route; methods may produce identical results.'
export const INTERMEDIATE_WARNING='The selected start already possesses intermediate privileges, so earlier policy decisions are excluded.'

export const profileKey=(row:{entry:string;target:string})=>`${row.entry}\u0000${row.target}`

export function profileIndex(value:TaskProfiles|null){
  return new Map((value?.profiles??[]).map(p=>[profileKey(p),p]))
}

/** Rank of a pair in the backend ranking (lower is better); unranked pairs go last. */
export function rankIndex(value:TaskProfiles|null){
  return new Map((value?.ranking??[]).map((r,i)=>[profileKey(r),i]))
}

export function warningsFor(p?:TaskProfile|null):string[]{
  if(!p||p.status!=='reachable')return []
  const out:string[]=[]
  if(p.routeCount===1)out.push(SINGLE_ROUTE_WARNING)
  if((p.intermediateOf?.length??0)>0)out.push(INTERMEDIATE_WARNING)
  return out
}

const plural=(n:number,word:string)=>`${n} ${word}${n===1?'':'s'}`
const bound=(p:TaskProfile)=>p.countsAreLowerBounds?'≥ ':''

/** One-line topology summary built only from measured profile fields. */
export function topologySummary(p:TaskProfile):string{
  if(p.status!=='reachable')return p.status==='profile_unavailable'?`Topology profile unavailable (${p.reason??'not computed'})`:
    p.status==='not_profiled'?'Topology profile not computed (time budget reached)':''
  const shared=p.sharedActions?.length??0
  return [`${bound(p)}${plural(p.modeledActions??0,'modeled action')}`,
    `${bound(p)}${plural(p.routeCount??0,'representative route')}`,
    `${plural(p.decisionPoints??0,'decision point')}`,
    shared?`${plural(shared,'action')} shared by all ${p.routeCount??0} representative routes`:`No action is shared by all ${p.routeCount??0} representative routes.`,
    `${plural(p.bypassRoutes??0,'route')} avoiding part of the shortest route`].join(' · ')
}
