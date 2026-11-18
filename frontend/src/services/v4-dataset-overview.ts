/** Automatic dataset overview (contract goal-a-v4-dataset-overview-v1): survey + structural verification of every in-scope
 *  entry → target pair, aggregated with an explicit coverage. Structural only: no Q table, return or P(goal) is read. */
export const OVERVIEW_CONTRACT='goal-a-v4-dataset-overview-v1'
export type OverviewState='queued'|'running'|'completed'|'partial'|'cancelled'|'failed'
export type PairState='VERIFIED'|'PARTIAL'|'NO_PATH_WITHIN_HORIZON'|'GOAL_ALREADY_SATISFIED'|'INCONCLUSIVE'|'FAILED'|'PENDING'

export type ActionView={actionId?:string;edgeKey?:string;actionType:string|null;sourceSid:string|null;sourceName:string|null;
  targetSid:string|null;targetName:string|null;relation:string|null;permissionHolder?:string|null;member?:string|null;
  semanticIdentity:string;remediationGroup:string}
export type ChokeGroup=ActionView&{pairs:{entry:string;entryName:string;target:string;targetName:string}[];pairCount:number;
  scopeClaim:'COMMON_BLOCKER_IN_SCOPE'|'BLOCKS_ALL_CHECKED_PAIRS'|'PER_PAIR_CHOKE';scopeText:string}
export type OverviewPairRow={entry:string;entryName:string;entryType?:string;target:string;targetName:string;status:PairState;
  reasonCode?:string|null;dStar:number|null;chokeCount:number;cutSetCount:number;singleEdgeChokeStatus?:string|null;
  singleEdgeSearch?:string|null;twoEdgeCutSearch?:string|null;candidateRegistry?:number|null;structuralComplete?:boolean|null}
export type OverviewCounts={entries:number;targets:number;eligiblePairs:number;surveyedPairs:number;notSurveyedPairs:number;
  goalAlreadySatisfied:number;reachableWithinH:number;noPathWithinH:number;inconclusiveSurvey:number;structurallyVerified:number;
  partialVerification:number;failedPairs:number;pendingOrOverBudget:number;pairsWithSingleEdgeChoke:number;
  verifiedPairsWithoutSingleEdgeChoke:number;minimalTwoEdgeCutSets:number;crossDomainPairsNotAnalyzed:number}
export type OverviewAggregate={aggregationContract:string;counts:OverviewCounts;
  coverage:{complete:boolean;concludedPairs:number;eligiblePairs:number;fraction:number|null;statement:string};
  chokes:ChokeGroup[];remediationGroups:{remediationGroup:string;actions:number;pairCount:number;note:string}[];
  pairsWithoutSingleEdgeChoke:{entry:string;entryName:string;target:string;targetName:string;dStar:number|null;cutSetCount:number}[];
  pairs:OverviewPairRow[];notes:string[]}
export type OverviewScope={profile:string;horizon:number;modelVersion:string;entries:number;targets:number;domains:string[];
  entryRule:string;targetRule:string;pairRule:string;orderRule:string;userScope:Record<string,string[]>;userScopeApplied:boolean;
  excludedEntriesByReason:Record<string,number>;crossDomainPairsNotAnalyzed:number;eligiblePairs:number;unknownScopeIds?:string[]}
export type Overview={overviewId:string;overviewContract:string;datasetSha256:string;state:OverviewState;final:boolean;
  progress?:{stage?:string;pairIndex?:number;pairsTotal?:number;entryName?:string;targetName?:string};
  aggregate:OverviewAggregate|null;scope:OverviewScope|null;stopReason?:string;attached?:boolean;
  run?:{processed:number;reused:number;computed:number;stopReason:string|null;seconds:number};
  usesQTableOrOutcomes:false;trainingStarted:false}
export type PairDetail={status:PairState;entry:string;entryName?:string;target:string;targetName?:string;dStar?:number|null;horizon?:number;profile?:string;
  reasonCode?:string;witness?:ActionView[]|null;chokes?:(ActionView&{proof:string})[];
  bypassWitnesses?:{blocked:ActionView;bypassWitness:ActionView[];dStarAfter:number}[];
  minimalCutSets?:{edges:ActionView[];size:number;minimal:boolean}[];inconclusive?:{blocked:string[];reason:string}[];
  coverage?:{singleEdgeSearch:string;twoEdgeCutSearch:string;largerCutSets:string;complete:boolean;stopReason:string|null;scopeNote:string;
    candidateRegistry?:{status:string;eligibleCandidates?:number}};singleEdgeChokeStatus?:string;expectedReturnComputed?:false}

const api='/api/analysis/grounded-v4'
async function call<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await fetch(path,init)
  if(!response.ok)throw new Error(await response.text()||`HTTP ${response.status}`)
  return await response.json() as T
}
export const listOverviews=(datasetId:string)=>call<{overviews:{overviewId:string;startedAt?:string;state:OverviewState|null}[]}>(`${api}/datasets/${encodeURIComponent(datasetId)}/overviews`)
export const getOverview=(id:string)=>call<Overview>(`${api}/overview/${encodeURIComponent(id)}`)
export const startOverview=(datasetId:string,body:Record<string,unknown>)=>call<Overview>(`${api}/datasets/${encodeURIComponent(datasetId)}/overview`,
  {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
export const cancelOverview=(id:string)=>call<Overview>(`${api}/overview/${encodeURIComponent(id)}/cancel`,{method:'POST'})
export const resumeOverview=(id:string)=>call<Overview>(`${api}/overview/${encodeURIComponent(id)}/resume`,{method:'POST'})
export const getPair=(id:string,entry:string,target:string)=>call<PairDetail>(`${api}/overview/${encodeURIComponent(id)}/pair?entry=${encodeURIComponent(entry)}&target=${encodeURIComponent(target)}`)

export const ACTIVE:OverviewState[]=['queued','running']
export const STATE_LABEL:Record<OverviewState,string>={queued:'Queued',running:'Running',completed:'Completed — every in-scope pair concluded',
  partial:'Partial — some pairs not concluded',cancelled:'Cancelled — finished pairs kept',failed:'Failed'}
/** Pair labels keep "no single-edge choke" (search complete) apart from "not concluded". */
export function pairLabel(row:{status:PairState;singleEdgeChokeStatus?:string|null;chokeCount?:number}){
  switch(row.status){
    case 'VERIFIED':return row.singleEdgeChokeStatus==='NO_SINGLE_EDGE_CHOKE'?'Verified · no single-edge choke':`Verified · ${row.chokeCount??0} single-edge choke(s)`
    case 'PARTIAL':return 'Structural verification incomplete (budget reached; not complete)'
    case 'NO_PATH_WITHIN_HORIZON':return 'No path within H=8'
    case 'GOAL_ALREADY_SATISFIED':return 'Goal already satisfied'
    case 'INCONCLUSIVE':return 'Survey inconclusive (limit)'
    case 'FAILED':return 'Failed (retried on resume)'
    default:return 'Not surveyed yet'
  }
}
export const CLAIM_LABEL:Record<ChokeGroup['scopeClaim'],string>={COMMON_BLOCKER_IN_SCOPE:'Common blocker in scope',
  BLOCKS_ALL_CHECKED_PAIRS:'Blocks every pair checked so far (coverage incomplete)',PER_PAIR_CHOKE:'Per-pair choke'}
export const trainable=(status:PairState)=>status==='VERIFIED'||status==='PARTIAL'

/** Pair category after the structural overview (exactly one per pair). "No single-edge choke" (complete search) is never
 *  merged with "not concluded"; a goal already satisfied is never a task to train. */
export type PairCategory='VERIFIED_WITH_SINGLE_EDGE_CHOKE'|'VERIFIED_NO_SINGLE_EDGE_CHOKE'|'GOAL_ALREADY_SATISFIED'|'NO_PATH_WITHIN_H'|'INCONCLUSIVE'|'FAILED'|'PENDING'
export function pairCategory(row:{status:PairState;chokeCount?:number}):PairCategory{
  switch(row.status){
    case 'VERIFIED':return (row.chokeCount??0)>0?'VERIFIED_WITH_SINGLE_EDGE_CHOKE':'VERIFIED_NO_SINGLE_EDGE_CHOKE'
    case 'GOAL_ALREADY_SATISFIED':return 'GOAL_ALREADY_SATISFIED'
    case 'NO_PATH_WITHIN_HORIZON':return 'NO_PATH_WITHIN_H'
    case 'PARTIAL':case 'INCONCLUSIVE':return 'INCONCLUSIVE'
    case 'FAILED':return 'FAILED'
    default:return 'PENDING'
  }
}
export const PAIR_FILTERS:[string,string][]=[['ALL','All pairs'],['WITH_CHOKE','Verified with choke'],['NO_CHOKE','Verified without single-edge choke'],
  ['GOAL','Goal already satisfied'],['NO_PATH','No path within H=8'],['NOT_CONCLUDED','Not concluded'],['FAILED','Failed']]
export function matchesFilter(row:{status:PairState;chokeCount?:number},filter:string){
  const c=pairCategory(row)
  switch(filter){
    case 'WITH_CHOKE':return c==='VERIFIED_WITH_SINGLE_EDGE_CHOKE'
    case 'NO_CHOKE':return c==='VERIFIED_NO_SINGLE_EDGE_CHOKE'
    case 'GOAL':return c==='GOAL_ALREADY_SATISFIED'
    case 'NO_PATH':return c==='NO_PATH_WITHIN_H'
    case 'NOT_CONCLUDED':return c==='INCONCLUSIVE'||c==='PENDING'
    case 'FAILED':return c==='FAILED'
    default:return true
  }
}
const CATEGORY_ORDER:PairCategory[]=['VERIFIED_WITH_SINGLE_EDGE_CHOKE','VERIFIED_NO_SINGLE_EDGE_CHOKE','INCONCLUSIVE','FAILED','PENDING','GOAL_ALREADY_SATISFIED','NO_PATH_WITHIN_H']
export const PAIR_SORTS:[string,string][]=[['RESULT','Structural result'],['CHOKES','Number of chokes'],['CUTS','Number of cut sets'],['DSTAR','d*'],['ENTRY','Entry'],['TARGET','Target']]
export function comparePairs(sort:string){
  const name=(x:string,y:string)=>x.localeCompare(y,'en-US')
  return (a:OverviewPairRow,b:OverviewPairRow)=>{
    switch(sort){
      case 'CHOKES':return b.chokeCount-a.chokeCount||name(a.entryName,b.entryName)
      case 'CUTS':return b.cutSetCount-a.cutSetCount||name(a.entryName,b.entryName)
      case 'DSTAR':return (b.dStar??-1)-(a.dStar??-1)||name(a.entryName,b.entryName)
      case 'ENTRY':return name(a.entryName,b.entryName)||name(a.targetName,b.targetName)
      case 'TARGET':return name(a.targetName,b.targetName)||name(a.entryName,b.entryName)
      default:return CATEGORY_ORDER.indexOf(pairCategory(a))-CATEGORY_ORDER.indexOf(pairCategory(b))||b.chokeCount-a.chokeCount||name(a.entryName,b.entryName)
    }
  }
}

/** Automatic deep-analysis plan (contract goal-a-v4-structural-planner-v2): representatives chosen from verified structural
 *  results only. Each representative is one pair; dataset-wide claims stay in the overview. */
export const PLANNER_CONTRACT='goal-a-v4-structural-planner-v2'
export const PAIR_SCOPE_NOTE='This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.'
export type PlanRole='PRIMARY_CHOKE'|'ADDITIONAL_CHOKE'|'BYPASS_CONTROL'|'LONGEST_PATH'|'CHOKE_GROUP_REPRESENTATIVE'
/** 'goal-a-v4-structural-planner-v3' -> 'v3' (shown in the plan card). */
export const plannerVersion=(contract:string)=>contract.match(/planner-(v\d+)$/)?.[1]??contract
export type GateView={status?:string;trainable?:boolean;stage?:string;observedStates?:number;observedStatesLowerBound?:number;observedActions?:number;stateLimit?:number;actionLimit?:number}
export type Representative={order:number;role:PlanRole;roleLabel:string;entry:string;entryName:string;target:string;targetName:string;
  category:PairCategory;dStar:number|null;chokes:(ActionView&{proof?:string})[];remediationGroups:string[];minimalCutSetCount:number;
  bypassWitnessCount:number;reasons:string[];rankComponents:{criterion:string;value:number|string}[];tieBreakKey:string;
  resourceGate:GateView|null;note:string|null;newlyRepresentedGroups?:string[]}
export type Plan={planContract:string;planId:string;datasetSha256:string;overviewId:string;overviewFingerprint:string;scopeFingerprint:string;
  profile:string;horizon:number;coverageComplete:boolean;status:'COMPLETE_SCOPE_PLAN'|'PARTIAL_COVERAGE_PLAN'|'NO_REPRESENTATIVE';
  primaryKind:'PRIMARY_CHOKE'|'BYPASS_CONTROL'|null;
  counts:{pairsInScope:number;concludedPairs:number;notConcluded:number;pending:number;inconclusive:number;failed:number;
    categories:Record<string,number>;chokeCandidates:number;bypassCandidates:number;candidateCount:number;chokeRemediationGroups:number;estimatedDeepAnalysisRuns:number};
  representatives:Representative[];representedChokeIdentities:string[];representedRemediationGroups:string[];
  notRepresentedGroups:{remediationGroup:string;identities:string[];pairCount:number}[];
  groupRepresentatives:Record<string,{entry:string;entryName:string;target:string;targetName:string;inPlan:boolean}>;
  rejectedByResourceGate:{entry:string;entryName:string;target:string;targetName:string;reason:string}[];
  plannerConfiguration:{maxChokeRepresentatives:number;maxBypassRepresentatives:number;maxLongestPathRepresentatives?:number;maxGateChecks:number};
  tieBreakRule:string;explanation:string[];createdAt:string|null;overviewState?:string}
export type PlanItem={order:number;role:PlanRole;roleLabel:string;entry:string;entryName:string|null;target:string;targetName:string|null;
  status:'pending'|'waiting_for_worker'|'running'|'completed'|'failed'|'refused'|'cancelled';analysisId:string|null;cache?:string;
  reused?:boolean;error?:unknown;jobStatus?:string;progress?:{stage?:string;episodesDone?:number;episodesTotal?:number;trainingSeconds?:number};note?:string}
export type PlanRun={runId?:string;overviewId:string;planId?:string;state:'none'|'running'|'completed'|'completed_with_errors'|'cancelled'|'interrupted';
  items:PlanItem[];planStatus?:string;coverageAtPlan?:{complete:boolean;concludedPairs:number;pairsInScope:number};
  overviewChangedSinceSnapshot?:boolean;snapshotNote?:string|null;attached?:boolean}
export type Provenance={analysisId:string;runs:{runId:string;overviewId:string;planId:string;role:PlanRole;roleLabel:string;selectionMode:string;
  planStatus:string;coverageAtPlan:{complete:boolean;concludedPairs:number;pairsInScope:number};reused:boolean}[];scopeNote:string}
const ovPath=(id:string)=>`${api}/overview/${encodeURIComponent(id)}`
export const getPlan=(id:string)=>call<Plan>(`${ovPath(id)}/representative-plan`)
export const recomputePlan=(id:string)=>call<Plan>(`${ovPath(id)}/representative-plan/recompute`,{method:'POST'})
export type AffectedPairs={pairs:{entry:string;entryName:string;target:string;targetName:string}[];pairCount:number;
  escalationRequiredPairs:number;fraction:number|null;scopeClaim:ChokeGroup['scopeClaim'];scopeText:string;choke:ActionView}
export const getAffectedPairs=(id:string,choke:string)=>call<AffectedPairs>(`${ovPath(id)}/chokes/${encodeURIComponent(choke)}/affected-pairs`)
export const startPlanRun=(id:string,body:{planId:string;entry?:string;target?:string})=>call<PlanRun>(`${ovPath(id)}/deep-analysis-plan/start`,
  {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
export const getPlanRun=(id:string)=>call<PlanRun>(`${ovPath(id)}/deep-analysis-plan/status`)
export const cancelPlanRun=(id:string)=>call<PlanRun>(`${ovPath(id)}/deep-analysis-plan/cancel`,{method:'POST'})
export const resumePlanRun=(id:string)=>call<PlanRun>(`${ovPath(id)}/deep-analysis-plan/resume`,{method:'POST'})
export const getProvenance=(analysisId:string)=>call<Provenance>(`${api}/plan-runs/by-analysis/${encodeURIComponent(analysisId)}`)
export const PLAN_STATUS_LABEL:Record<Plan['status'],string>={COMPLETE_SCOPE_PLAN:'Complete scope plan',PARTIAL_COVERAGE_PLAN:'Partial coverage plan',
  NO_REPRESENTATIVE:'No representative'}
export const ITEM_LABEL:Record<PlanItem['status'],string>={pending:'Pending',waiting_for_worker:'Waiting for the worker',running:'Running',
  completed:'Completed',failed:'Failed (retried on resume)',refused:'Refused by the backend (not trained)',cancelled:'Cancelled before start'}
export const PLAN_ACTIVE:PlanRun['state'][]=['running']
