// Selector-v2 recommendation payload (GET …/task-profiles → recommendation) for frontend tests.
type T={entry:string;entryName:string;target:string;targetName:string;profile:string;dStar:number}
const task=(t:T,rank:number,status:string)=>({entry:t.entry,entryName:t.entryName,target:t.target,targetName:t.targetName,
  selectorProfile:t.profile,lexicographicRank:rank,features:{dStar:t.dStar,representativeRouteCount:rank===1?2:1},
  recommendationReasons:rank===1?['2 representative route(s)','resource gate passed: 10 universe states ≤ 2000, 5 actions ≤ 200']:['1 representative route(s)'],
  resourceStatus:status,resourceEstimate:status==='RESOURCE_OK'?{status,stage:'full_profile_universe',observedStates:10,observedStatesLowerBound:10,
    observedActions:5,stateLimit:2000,actionLimit:200,exact:true}:null})
export function recommendationOf(dataset:string,rec:T|null,alternatives:T[]=[],rejected:{t:T;lowerBound:number}[]=[]){
  return {selectorContract:'goal-a-v4-topology-selector-v2',resourceGateContract:'goal-a-v4-resource-gate-v1',budgetVersion:'demo-operational-budget-v1',
    datasetSha256:dataset,status:rec?'RECOMMENDED':'NO_RECOMMENDABLE_TASK',recommendedTask:rec?task(rec,1,'RESOURCE_OK'):null,
    alternatives:alternatives.map((a,i)=>task(a,i+2,'RESOURCE_UNKNOWN')),
    rejected:rejected.map(({t,lowerBound},i)=>({...task(t,i+2,'RESOURCE_LIMIT_EXCEEDED'),stage:'topology_lower_bound',
      reason:'resource estimate already over the operational budget',
      resourceEstimate:{status:'RESOURCE_LIMIT_EXCEEDED',stage:'topology_lower_bound',observedStatesLowerBound:lowerBound,observedActions:900,stateLimit:2000,actionLimit:200,exact:false}})),
    candidates:(rec?1:0)+alternatives.length+rejected.length,gateChecks:rec?1:0}
}
