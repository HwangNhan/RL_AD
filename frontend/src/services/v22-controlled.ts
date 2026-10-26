/** Types and safe formatters for the V2.2 Controlled benchmark API (/api/v2-2/*). Every number shown comes from that API. */

export const V22_CONTRACT = 'V2.2_CONTROLLED'
export const DASH = '—'

export interface ClaimInfo {role:string;policyClaimAllowed:boolean;policyIsDiagnosticOnly:boolean;chokePointClaimAllowed:boolean;note:string}
export interface ControlledTask {
  taskId:string;entry:string;entryName:string;target:string;targetName:string;goalMode:string;horizon:number
  demoRole:string;headline:string;chokeScope:boolean;claims:ClaimInfo
}
export interface Eligibility {
  eligible:boolean;datasetId:string;contract:string;reason:string|null;sourceZipSha256:string|null;registrySha256?:string
  datasetClass:string|null;group?:string;synthetic?:boolean;empirical?:boolean;topologyOverlay?:boolean;purpose?:string;tasks:ControlledTask[]
}
export interface RouteStep {actionId:string;type:string;capability?:string|null;sourceName:string;targetName:string;pSuccess:number|null;pDetect:number|null}
export interface SeedValue {seed:number;expectedReturn:number|null;qOverDp:number|null;goalProbability:number|null;replayValid:boolean;invalidActions:number}
export interface MethodResult {
  label:string;role:'baseline'|'oracle'|'learner';expectedReturn:number|null;goalProbability:number|null;blockedProbability:number|null
  modeledDetections:number|null;expectedSteps:number|null;routeHops:number;route:RouteStep[];replayValid:boolean;evaluationSeconds:number|null
  qOverDp?:number|null;routeAgreement?:{seedsWithThisRoute:number;seeds:number};seedValues?:SeedValue[]
}
export interface WinTieLoss {win:number;tie:number;loss:number;seeds:number;meanDifference:number|null}
export interface ChokeCandidate {rank:number;key:string;relation:string;capability?:string|null;sourceName:string;targetName:string;score:number|null;coverage:number|null;groundTruthPositive:boolean}
export interface ChokeMethod {metrics:{returned?:number;positives?:number;first_positive_rank?:number|null;hit_at_1?:number|null;hit_at_3?:number|null;recall_at_3?:number|null};top:ChokeCandidate[];candidateCount:number}
export interface ChokeComparison {
  groundTruthStatus:string;groundTruthDefinition?:string;positiveCount?:number;candidateUniverse?:number;negatives?:number;note?:string
  rollout?:{episodes:number;trainingSeeds:number[];replayChecked:boolean};methods:Record<string,ChokeMethod>
  seedStability?:{top1Agreement:number|null;meanHitAt3:number|null;meanRecallAt3:number|null}
  perSeed?:{seed:number;top1:string|null;top1IsPositive:boolean;hitAt1:number|null;hitAt3:number|null;firstPositiveRank:number|null}[]
}
export interface V22Result {
  status:string;evaluationContract:string;contractCompatible:boolean;scopeNotice:string
  datasetClassification:{datasetClass:string;synthetic:boolean;empirical:boolean;topologyOverlay:boolean;purpose:string}
  integrity:{passed:boolean;sourceZipSha256:string;registrySha256:string;configSha256:string;riskTableSha256:string;frozenEnvironment:string
    riskFreezeSha256:string;qFreezeSha256:string;lockedPlanSha256:string;lockedPlan:string;amendmentSha256:string}
  task:{taskId:string;entry:string;entryName:string;target:string;targetName:string;goalMode:string;horizon:number;demoRole:string;headline:string}
  sizes:{sliceActions:number;catalogActions:number;decisionStates:number}
  training:{algorithm:string;episodesPerSeed:number;seeds:number[];exploration:string;candidate:string;configFrozen:boolean}
  methods:Record<'bfs'|'static_dijkstra'|'replanning_dijkstra'|'exact_dp'|'q_learning',MethodResult>
  policyComparison:{evaluator:string;oracle:string;winTieLoss:Record<string,WinTieLoss>;qOverDpMean:number|null;qOverDpWorstSeed:number|null
    exactValues:Record<string,number|null>}
  chokePointComparison:ChokeComparison|null
  qualityGate:{policyGate:{pass:boolean;checks:Record<string,boolean>;means:Record<string,number|null>;worstQOverDp:number|null}
    commonEvaluator:boolean;discriminative:boolean;adaptiveValueGap:number|null;minAdaptiveValueGap:number;policySwitchStates:number;reasons:string[]}
  claimScope:ClaimInfo&{policyClaim:string;chokePointClaim:string;dpIsOracleNotBaseline:boolean;universalSuperiorityClaimed:boolean}
  limitations:string[];timingsSeconds:Record<string,number>;totalSeconds:number
}
export interface V22Job {
  jobId:string;contract:string;datasetId:string;taskId:string;status:'running'|'completed'|'failed'|'interrupted'
  progress?:{phase:string;fraction:number};elapsedSeconds?:number;result?:V22Result;error?:{code:string;message:string}
}
export interface V22HistoryRow {jobId:string;contract:string;datasetId:string;taskId:string;status:string;finishedAt:string;totalSeconds:number|null;policyClaim:string|null;chokePointClaim:string|null}

export const isNum = (value:unknown):value is number => typeof value==='number' && Number.isFinite(value)
export const pct = (value:unknown,digits=2) => isNum(value) ? `${(value*100).toLocaleString('vi-VN',{maximumFractionDigits:digits})}%` : DASH
export const num = (value:unknown,digits=3) => isNum(value) ? value.toLocaleString('vi-VN',{maximumFractionDigits:digits}) : DASH
export const rank = (value:unknown) => isNum(value) ? `#${value}` : DASH
export const shortHash = (value:unknown) => typeof value==='string' && value ? value.slice(0,12) : DASH

export const roleLabel:Record<string,string> = {
  policy_primary:'So sánh chính sách', policy_and_choke_primary:'Chính sách + choke point',
  choke_primary_policy_diagnostic:'Choke point (chính sách chỉ chẩn đoán)',
}
export const taskBadge:Record<string,string> = {
  t5_late_branch:'Demo cân bằng nhất', t6_nested_switch:'Khác biệt choke-point rõ nhất',
  t4_three_routes:'Ba tuyến song song', t1_admin_vs_acl:'Policy comparison', t2_two_step_prefix:'Policy comparison', t3_admin_vs_acl_variant:'Policy comparison',
}
export const errorTitle:Record<string,string> = {
  dataset_not_controlled_v22:'Dataset không phải graph V2.2 controlled', task_not_in_dataset:'Task không thuộc dataset',
  task_not_in_graph:'Entry/target không có trong graph', task_name_mismatch:'Tên entry/target không khớp registry',
  frozen_config_violated:'Cấu hình V2.2 đã khóa bị thay đổi', evaluator_mismatch:'Evaluator không khớp giá trị chính xác',
  dp_too_large:'DP chính xác vượt ngân sách', timeout:'Quá thời gian giới hạn', worker_crashed:'Tiến trình bị dừng đột ngột',
  interrupted:'Phân tích bị gián đoạn', internal_error:'Lỗi nội bộ', registry_invalid:'Registry V2.2 không hợp lệ',
}

/** A result is only rendered as V2.2 when the backend says so AND the fields the views need are present. */
export function isCompleteV22(result:unknown):result is V22Result {
  const r = result as Partial<V22Result>|null|undefined
  return Boolean(r && r.evaluationContract===V22_CONTRACT && r.contractCompatible===true && r.methods && r.methods.q_learning && r.methods.exact_dp
    && r.methods.bfs && r.methods.static_dijkstra && r.methods.replanning_dijkstra && r.policyComparison?.winTieLoss && r.qualityGate && r.claimScope
    && r.training && r.task && r.datasetClassification && Array.isArray(r.limitations))
}
