/** Types, API client and safe formatters for the RL_ADPATH_V2_2_UNIFIED contract (/api/analysis/*).
 * Mirrors schemas/v22_unified_result.schema.json exactly; see docs/V22_UNIFIED_CONTRACT.md.
 * Every number/label shown comes from this backend result — the frontend never invents a metric. */
import type {ChokeMethodView,RemovalCheck,RequiredEdges} from './choke-semantics'
import {apiJson} from './research-report'
import type {SearchProgress,SurveyCoverage} from './survey-language'

export const UNIFIED_CONTRACT = 'RL_ADPATH_V2_2_UNIFIED'
export const DASH = '—'
export const NO_DATA = 'Chưa có dữ liệu'

export type AnalysisLevel = 'adaptive_comparison'|'path_and_choke_point'|'unreachable'|'inconclusive'
export type GroundTruthStatus = 'complete'|'inconclusive'|'not_applicable'
export type ComparisonStatus = 'eligible'|'exploratory_not_eligible'|'not_eligible'|'not_run'|'inconclusive'
export type MethodRole = 'baseline'|'oracle'|'learner'
export type ChokeLabel = 'hard_internal_choke_point'|'hard_terminal_transition'|'high_impact_dependency'|'not_choke_point'|'inconclusive'
export type RemovalReachability = 'reachable'|'unreachable'|'inconclusive'|'not_checked'
export type ChokeGroundTruthStatus = 'complete'|'inconclusive'|'not_checked'

export interface RouteStep {
  action_id:string;type:string;capability?:string|null;source_name:string;target_name:string
  source_id?:string|null;target_id?:string|null
}
export interface Route {method:string;hops:number;steps:RouteStep[]}

export interface AdaptiveGate {
  pass:boolean|null;status?:string;reasons:string[];adaptive_value_gap?:number|null;min_adaptive_value_gap?:number
  policy_switch_states?:number;uses_q_table_or_outcomes:false
}

export interface MethodResult {
  role:MethodRole;objective:string;expected_return:number|null;goal_probability?:number|null
  replay_valid:boolean;evaluator?:string;qOverDp?:number|null;convergence?:Record<string,unknown>
  /** Same exact evaluator as expected_return; absent in results written before these were exposed. */
  blockedProbability?:number|null;modeledDetections?:number|null;expectedSteps?:number|null
}

export interface WinTieLoss {win:number;tie:number;loss:number;seeds:number}

export interface ChokeIdentity {
  kind:string;subtype:'permission_dependency'|'observed_relation'|'capability_dependency'
  source:string;target:string;relation:string;capability?:string|null
  source_name?:string;target_name?:string
  /** Canonical dependency identity from the ground truth; present on current results. */
  key?:string|null
}

/** Identity of one dependency/edge, stable across a choke point and the route step that uses it.
 *
 * A MultiDiGraph can hold several edges between the same pair, so the endpoints alone are not an identity:
 * the capability (or relation/type when there is none) is what separates them. */
export function dependencyKey(
  value:{source?:string;target?:string;source_id?:string|null;target_id?:string|null;
         relation?:string;type?:string;capability?:string|null}):string {
  const source = value.source ?? value.source_id ?? ''
  const target = value.target ?? value.target_id ?? ''
  const edge = value.capability || value.relation || value.type || ''
  return `${source}|${target}|${edge}`
}
export interface ChokeCounterfactual {
  status:'complete_reachable'|'complete_unreachable'|'inconclusive_timeout'|'inconclusive_max_states'|'replay_failed'|'removal_not_applicable'
  paths_after_removal?:number|null
}
export interface ChokePoint {
  identity:ChokeIdentity;scope:'internal_dependency'|'terminal_transition';coverage:number
  counterfactual?:ChokeCounterfactual|null;removal_reachability?:RemovalReachability
  ground_truth_status:ChokeGroundTruthStatus;label:ChokeLabel;replay_evidence?:Record<string,unknown>
}

export interface UnifiedDataset {
  dataset_id:string;entry:string|null;entry_name:string|null;target:string|null;target_name:string|null
  goal_mode:string|null;horizon:number|null;action_model_version?:string
}
/** A pair that explains a "no task selected" outcome. It is never the official task. */
export interface DiagnosticCandidate {
  entry?:string|null;entry_name?:string|null;target?:string|null;target_name?:string|null
  goal_mode?:string|null;horizon?:number|null;search_status?:string;note?:string
}
export interface UnifiedIntegrity {risk_frozen:boolean;q_frozen:boolean;risk_freeze_sha256?:string;q_freeze_sha256?:string;source_zip_sha256?:string|null}
export interface GraphSummary {nodes?:number;edges?:number;actions?:number;slice_actions?:number}
export interface ArtifactManifest {result_path?:string|null;config_files?:Record<string,string>}

/** Optional sections an auto workflow run adds. A manual run omits them, so every field is optional here. */
export interface WorkflowSection {
  workflow_version:string;mode:'auto'|'manual';source_filename?:string|null;source_zip_sha256?:string|null
  dataset_id?:string|null;dataset_reused?:boolean;parent_run_id?:string|null;stages?:string[]
  elapsed_seconds?:number|null
}
export interface TaskSelectionSection {
  selector_version:string;uses_q_table_or_outcomes:false;mode?:'auto'|'manual'
  outcome:'selected'|'unreachable'|'inconclusive'|'no_eligible_target'
  candidate_pairs_considered?:number;shortlisted_pairs?:number;complete_pairs?:number;reachable_pairs?:number
  adaptive_pairs?:number;inconclusive_pairs?:number;unvisited_pairs?:number
  timeout_pairs?:number;state_limit_pairs?:number;not_evaluated_pairs?:number;pairs_generated?:number
  selection_scope?:'complete'|'partial'
  selection_classification?:'adaptive_verified'|'path_verified_non_adaptive'|'path_verified_gate_inconclusive'|'no_verified_task'
  selection_purpose?:'adaptive_comparison'|'path_and_choke_point'|null
  selected?:Record<string,unknown>|null;selection_reasons?:string[]
  rejected_reason_counts?:Record<string,number>;search_budgets?:Record<string,number>
  effective_search_limits?:Record<string,number>;tie_break_digest?:string;selection_seconds?:number|null
  stop_reason?:string;selection_strategy?:string;selected_is_best_so_far?:boolean
  verified_witness?:VerifiedRoute|null;coverage?:SelectionCoverage
  // selector v3: scheduling metadata for deeper retries (nothing here is a verdict about a candidate)
  retry_queue?:RetryQueueEntry[];retry_pending_count?:number;selection_final?:boolean
  retry_policy?:{retry_capable:boolean;profile:string;deep_execution:boolean}
  shortlist_diversity?:{distinct_entries?:number;max_per_entry?:number;distinct_targets?:number}
}
export type CandidateClass = 'adaptive_verified'|'adaptive_potential'|'path_verified_multi_route_non_adaptive'
  |'path_verified_single_route'|'inconclusive_without_adaptive_signal'|'complete_unreachable'
export interface RetryQueueEntry {
  entry?:string|null;target?:string|null;digest?:string;candidate_class:CandidateClass;retry_priority:number
  adaptive_signals?:string[];needs_retry:boolean;search_status?:string|null;limited_stage?:string|null
}
export type EvidenceLevel = 'exact'|'verified_path_partial'|'scalable_summary'
/** A route that replayed successfully in AttackPathEnv. It is never claimed minimal or exhaustive. */
export interface VerifiedRoute {
  method?:string;evidence_level?:'verified_path_partial';minimality_proven:false;hops:number;steps:RouteStep[]
  replay:{valid:true;goal_reached:true;steps_checked?:number};enumeration_status?:string
  entry?:string|null;entry_name?:string|null;target?:string|null;target_name?:string|null
  goal_mode?:string|null;horizon?:number|null;note?:string
}
export interface SelectionCoverage {
  exhaustive?:SurveyCoverage
  shortlist?:{shortlisted?:number;considered?:number;complete?:number;inconclusive?:number;unvisited?:number}
  universe?:{eligible_targets?:number;pairs_generated?:number;prescreened?:number;evaluated_exact?:number
    not_evaluated?:number;scope?:string}
}
export interface ResultCoverage extends SelectionCoverage {
  selected_task?:{selected:boolean;evidence_level:EvidenceLevel;gate:boolean|null
    choke_points:'verified'|'unknown';route:'exact'|'verified_partial'|'none'}
}
export interface RewardPoint {episode:number;mean_return:number;success_rate:number}
export interface SeedValue {seed:number;expectedReturn?:number|null;qOverDp?:number|null;replayValid?:boolean
  episodes?:number;firstSuccessEpisode?:number|null;trainingSuccessRate?:number|null;qTableSize?:number
  trainingSeconds?:number|null;meanReturnFinal100?:number|null;successRateFinal100?:number|null
  rewardCurve?:RewardPoint[];convergence?:Record<string,unknown>}
export interface TrainingSummarySection {
  trained:boolean;not_trained_reason?:string;candidate?:string;episodes_per_seed?:number;exploration?:string
  alpha?:number;gamma?:number;alpha_schedule?:string;reverse_episode_replay?:boolean
  seeds?:number[];seed_count?:number;completed_seeds?:number;seed_values?:SeedValue[]
  expected_return?:number|null;q_over_dp?:number|null;goal_probability?:number|null
  replay_valid?:boolean|null;seconds_per_seed?:number|null;config_frozen?:boolean
  first_success_episode?:number|null;mean_training_success_rate?:number|null;max_q_table_size?:number|null
  reward_curves?:{seed:number;points:RewardPoint[]}[];convergence?:Record<string,unknown>|null
  seed_source?:{plan:string;key:string}
}
export interface EvidenceSummarySection {
  integrity?:UnifiedIntegrity|null;artifact_manifest?:ArtifactManifest|null;ground_truth_status?:string|null
  choke_point_count?:number|null;hard_choke_point_count?:number|null;all_methods_replay_valid?:boolean|null
  candidate_count?:number|null;not_choke_point_count?:number|null;inconclusive_choke_point_count?:number|null
  replay_evidence_present?:boolean|null;limitations?:string[]|null
}

export interface GroundedC5Step {actionId:string;type:string;sourceName:string;targetName:string;padding?:boolean}
export interface GroundedC5 {
  status:'complete'|'failed';reason?:string;method?:string;episodes?:number;seed?:number;horizon?:number
  expected_return?:number;p_goal?:number;p_detected?:number;expected_actions?:number;training_seconds?:number
  route?:{steps:GroundedC5Step[];reaches_goal:boolean}
  choke?:ChokeMethodView & {status:string;note:string;scope:string}
  choke_by_method?:Record<string,ChokeMethodView>;semantics_version?:string;occupancy_unit?:string;occupancy_horizon?:number
  required_edges?:RequiredEdges[];removal_checks?:RemovalCheck[];manifest_sha256?:string
}
export interface ResultEngine {schema_name_is_not_the_engine:boolean;q_learning:string|null;path_and_dependency_enumeration:string;enumeration_horizon:number;c5_horizon:number|null}
export interface UnifiedResult {
  grounded_c5?:GroundedC5|null
  engine?:ResultEngine
  contract_version:'RL_ADPATH_V2_2_UNIFIED';run_id:string;analysis_level:AnalysisLevel
  ground_truth_status:GroundTruthStatus;comparison_status:ComparisonStatus
  dataset:UnifiedDataset;task_status?:TaskStatus;evidence_level?:EvidenceLevel;verified_route?:VerifiedRoute|null;coverage?:ResultCoverage;diagnostic_candidate?:DiagnosticCandidate|null;integrity:UnifiedIntegrity;graph_summary:GraphSummary
  routes:Route[];adaptive_gate:AdaptiveGate;methods:Record<string,MethodResult>
  win_tie_loss?:Record<string,WinTieLoss>;choke_points:ChokePoint[];limitations:string[]
  artifact_manifest:ArtifactManifest
  workflow?:WorkflowSection;task_selection?:TaskSelectionSection
  training_summary?:TrainingSummarySection;evidence_summary?:EvidenceSummarySection
  graph_provenance?:Record<string,unknown>;risk_matrix?:Record<string,unknown>[]
  remediation_analysis?:{metric:string;scope:string;baseline_paths:number;evaluated_candidates?:number
    top_candidates:Record<string,unknown>[]}
}

/** Machine-readable stage from the backend plus its Vietnamese label; the UI never invents a stage. */
export interface StageProgress {stage?:string;label?:string;fraction?:number;phase?:string;detail?:Record<string,unknown>}

export type AnalysisDepth='standard'|'deep'
/** What the backend knows about an unfinished run after a crash or restart. Absent on runs that predate checkpoints. */
export interface RecoveryInfo {classification:'completed'|'cancelled'|'cancelling'|'cancelling_orphan'|'running'|'running_orphan'|'resumable'|'fingerprint_mismatch'|'deadline_exhausted'|'crashed_unrecoverable'
  reason?:string;fields?:string[];remaining_seconds?:number|null;checkpoint_at?:string;attempts_committed?:number;resume_count?:number
  no_absolute_deadline?:boolean;stop_reason?:string|null}
export interface UnifiedJob {
  runId:string;contractVersion:string;mode?:'auto'|'manual';datasetId:string|null
  entry?:string|null;target?:string|null;entryName?:string|null;targetName?:string|null
  status:'running'|'completed'|'failed'|'interrupted'|'resumable';progress?:StageProgress
  phase?:string;label?:string;fraction?:number
  sourceFilename?:string|null;sourceZipSha256?:string|null;datasetReused?:boolean|null;parentRunId?:string|null
  elapsedSeconds?:number|null;timeoutSeconds?:number;result?:UnifiedResult;error?:{code:string;message:string}
  analysisDepth?:AnalysisDepth;cancelRequested?:boolean;recovery?:RecoveryInfo;taskSelectionMode?:TaskSelectionMode
  selectionScope?:'complete'|'partial'|null;selectionStopReason?:string|null
  selectionInconclusivePairs?:number|null;selectionNotEvaluatedPairs?:number|null
  /** Exhaustive Auto (GD8): how far the survey of the whole candidate universe got; absent for runs made by the older selector. */
  selectionUnvisitedPairs?:number|null
  selectionStrategy?:string|null;noAbsoluteDeadline?:boolean;surveyCoverage?:SurveyCoverage|null
  surveyProgress?:{coverage?:SurveyCoverage;pair?:{entry_name?:string;target_name?:string;priority_band?:string}|null;round?:number|null;batch?:number|null
    search?:SearchProgress|null;window?:{index:number;of:number}|null;best_so_far?:{entry_name?:string;target_name?:string;adaptive_gate_pass?:boolean|null}|null}|null
  pauseReason?:{code:string;message:string}
}
export interface UnifiedHistoryRow {
  runId:string;contractVersion:string;mode?:'auto'|'manual';datasetId:string|null
  entry?:string|null;target?:string|null;entryName?:string|null;targetName?:string|null
  status:string;finishedAt:string;analysisLevel:AnalysisLevel|null;comparisonStatus:ComparisonStatus|null
  sourceFilename?:string|null;sourceZipSha256?:string|null;datasetReused?:boolean|null;parentRunId?:string|null
  phase?:string;label?:string;fraction?:number;startedAt?:string|null;elapsedSeconds?:number|null
  taskStatus?:TaskStatus|null;evidenceLevel?:EvidenceLevel|null;chokePointCount?:number|null;diagnosticCandidate?:DiagnosticCandidate|null;qOverDp?:number|null;winTieLoss?:Record<string,WinTieLoss>|null
  selectionScope?:'complete'|'partial'|null;selectionStopReason?:string|null
  selectionInconclusivePairs?:number|null;selectionNotEvaluatedPairs?:number|null
  /** Exhaustive Auto (GD8): how far the survey of the whole candidate universe got; absent for runs made by the older selector. */
  selectionUnvisitedPairs?:number|null
  selectionStrategy?:string|null;noAbsoluteDeadline?:boolean;surveyCoverage?:SurveyCoverage|null
  surveyProgress?:{coverage?:SurveyCoverage;pair?:{entry_name?:string;target_name?:string;priority_band?:string}|null;round?:number|null;batch?:number|null
    search?:SearchProgress|null;window?:{index:number;of:number}|null;best_so_far?:{entry_name?:string;target_name?:string;adaptive_gate_pass?:boolean|null}|null}|null
  pauseReason?:{code:string;message:string}
  error?:{code:string;message:string}
}

/** Stage ids the auto workflow reports, in pipeline order, with the label shown when the backend omits one. */
export const STAGE_ORDER = ['receiving_zip','validating_zip','importing_dataset','building_graph','verifying_graph_provenance',
  'discovering_task','enumerating_paths','validating_choke_points','checking_adaptive_gate','training',
  'evaluating_baselines','replaying','committing_evidence','completed'] as const
export const stageLabel:Record<string,string> = {
  receiving_zip:'Nhận tệp ZIP',validating_zip:'Kiểm tra tệp ZIP',importing_dataset:'Nhập dữ liệu vào registry',
  building_graph:'Dựng graph và danh mục hành động',verifying_graph_provenance:'Đóng gói và kiểm tra nguồn Neo4j',discovering_task:'Tự chọn mục tiêu phân tích',
  enumerating_paths:'Liệt kê đường tấn công chính xác',validating_choke_points:'Kiểm chứng nút thắt bằng phản thực tế',
  checking_adaptive_gate:'Kiểm tra cơ hội thích ứng',training:'Huấn luyện Q-learning',
  evaluating_baselines:'Đánh giá Dijkstra/DP',replaying:'Replay và kiểm tra tính hợp lệ',
  committing_evidence:'Khóa bằng chứng',completed:'Hoàn tất',
}
/** Demo-mode stepper: the pipeline grouped into the four steps a viewer needs to follow. */
export const DEMO_STEPS:{key:string;label:string;stages:string[]}[] = [
  {key:'import',label:'Nhập dữ liệu',stages:['receiving_zip','validating_zip','importing_dataset','building_graph','verifying_graph_provenance']},
  {key:'discover',label:'Chọn mục tiêu',stages:['discovering_task']},
  {key:'verify',label:'Kiểm chứng đường và nút thắt',stages:['enumerating_paths','validating_choke_points','checking_adaptive_gate']},
  {key:'learn',label:'Học và so sánh',stages:['training','evaluating_baselines','replaying','committing_evidence','completed']},
]

export const isNum = (value:unknown):value is number => typeof value==='number' && Number.isFinite(value)
export const pct = (value:unknown,digits=2) => isNum(value) ? `${(value*100).toLocaleString('vi-VN',{maximumFractionDigits:digits})}%` : NO_DATA
export const num = (value:unknown,digits=3) => isNum(value) ? value.toLocaleString('vi-VN',{maximumFractionDigits:digits}) : NO_DATA

/** A result is only rendered as the unified contract when the backend says so AND the fields this UI needs are present. */
export function isUnifiedResult(value:unknown):value is UnifiedResult {
  const r = value as Partial<UnifiedResult>|null|undefined
  return Boolean(r && r.contract_version===UNIFIED_CONTRACT && typeof r.run_id==='string'
    && r.analysis_level && r.dataset && r.integrity && Array.isArray(r.routes) && r.adaptive_gate
    && r.methods && typeof r.methods==='object' && Array.isArray(r.choke_points) && Array.isArray(r.limitations))
}

export type TaskStatus = 'selected'|'not_selected'|'legacy_unknown'
/** Read-side adapter. Only explicit evidence (marker, diagnostic candidate, receipt, manual mode) says whether a
 *  task was selected; the analysis level never does. Without evidence a legacy result stays `legacy_unknown`. */
export function taskStatusOf(r:UnifiedResult):TaskStatus {
  const marker = r.task_status
  if (marker === 'selected' || marker === 'not_selected') return marker
  if (r.diagnostic_candidate) return 'not_selected'
  const receipt = r.task_selection as {selected?:unknown}|undefined
  if (receipt && 'selected' in receipt) return receipt.selected ? 'selected' : 'not_selected'
  if (r.workflow?.mode === 'manual') return 'selected'
  if (r.analysis_level !== 'inconclusive' && r.analysis_level !== 'unreachable' && r.dataset?.entry) return 'selected'
  return 'legacy_unknown'
}
export const hasSelectedTask = (r:UnifiedResult) => taskStatusOf(r) !== 'not_selected' && Boolean(r.dataset?.entry && r.dataset?.target)
export function diagnosticCandidateOf(r:UnifiedResult):DiagnosticCandidate|null {
  if (taskStatusOf(r) !== 'not_selected') return null
  if (r.diagnostic_candidate) return r.diagnostic_candidate
  return r.dataset?.entry ? {...r.dataset} : null
}
/** Gate wording: only an evaluated, selected task can read as passed or failed. */
export function gateText(r:UnifiedResult,passed='Đạt',failed='Chưa đạt'):string {
  const status = taskStatusOf(r)
  if (status === 'not_selected' || r.adaptive_gate.pass === null || r.adaptive_gate.pass === undefined) return 'Chưa kết luận'
  if (status === 'legacy_unknown' && r.analysis_level === 'inconclusive') return 'Chưa kết luận'
  return r.adaptive_gate.pass ? passed : failed
}
/** Evidence level of the result. Stored value when present; otherwise derived the way the backend derives it. */
export function evidenceLevelOf(r:UnifiedResult):EvidenceLevel {
  if (r.evidence_level === 'exact' || r.evidence_level === 'verified_path_partial' || r.evidence_level === 'scalable_summary')
    return r.evidence_level
  if (r.ground_truth_status === 'complete') return 'exact'
  return r.verified_route ? 'verified_path_partial' : 'scalable_summary'
}
export const evidenceLevelText:Record<EvidenceLevel,string> = {
  exact:'Bằng chứng exact: đã liệt kê và kiểm chứng đầy đủ',
  verified_path_partial:'Đã xác minh một đường; exact enumeration chưa hoàn tất',
  scalable_summary:'Chưa có đường nào được xác minh; chỉ có thống kê graph và phạm vi khảo sát',
}
/** Choke points are only a verified count (possibly 0) when the exact ground truth finished for a selected task. */
export const chokeKnown = (r:UnifiedResult) => taskStatusOf(r) !== 'not_selected' && r.ground_truth_status === 'complete'
export const NO_TASK_MESSAGE = 'Chưa xác định được task phù hợp trong phạm vi đã khảo sát.'

export const analysisLevelLabel:Record<AnalysisLevel,string> = {
  adaptive_comparison:'So sánh thích ứng (có cơ hội chính sách thay đổi theo trạng thái)',
  path_and_choke_point:'Đường tấn công và choke point (không đủ cơ hội thích ứng)',
  unreachable:'Không thể tới mục tiêu',
  inconclusive:'Chưa thể kết luận',
}
export const methodObjectiveLabel:Record<string,string> = {
  minimize_static_additive_cost:'Dijkstra: tối thiểu chi phí cộng tĩnh',
  minimize_expected_cost_replanning_on_every_decision:'Dijkstra lập lại kế hoạch: tối thiểu chi phí kỳ vọng, tính lại ở mỗi quyết định',
  maximize_discounted_state_dependent_return:'Q-learning: tối đa expected return phụ thuộc trạng thái',
  upper_bound_not_a_baseline:'DP chính xác: cận trên oracle, không phải baseline để so sánh thắng/thua',
}
export const roleLabel:Record<MethodRole,string> = {baseline:'Baseline',oracle:'Oracle (cận trên, không phải baseline)',learner:'Learner'}
export const chokeLabelText:Record<ChokeLabel,string> = {
  hard_internal_choke_point:'Hard choke point (dependency nội bộ)',
  hard_terminal_transition:'Hard choke point (transition cuối)',
  high_impact_dependency:'Dependency ảnh hưởng cao',
  not_choke_point:'Không phải choke point',
  inconclusive:'Chưa đủ bằng chứng',
}
/** Fixed-token adaptive-gate reasons, Vietnamese. Dynamic tokens (adaptive_value_gap_<value>_below_<threshold>) are
 * parsed by regex below, never hard-coded per value. An unmapped token is shown as-is with an explicit "not mapped"
 * prefix -- never dropped, never crashes. */
const GATE_REASON_FIXED:Record<string,string> = {
  fewer_than_2_route_groups:'Dataset có ít hơn hai nhóm đường tấn công độc lập.',
  no_shared_branching_state:'Không tìm thấy trạng thái rẽ nhánh chung giữa các đường.',
  dp_action_never_changes_with_alert_or_failure:'Hành động tối ưu không thay đổi theo cảnh báo hoặc thất bại.',
}
const GATE_GAP_PATTERN = /^adaptive_value_gap_([0-9]+(?:\.[0-9]+)?)_below_([0-9]+(?:\.[0-9]+)?)$/

function formatGateReasonToken(token:string):string {
  const fixed = GATE_REASON_FIXED[token]
  if (fixed) return fixed
  const gap = GATE_GAP_PATTERN.exec(token)
  if (gap) {
    const value = Number(gap[1]).toLocaleString('vi-VN',{maximumFractionDigits:3})
    const threshold = Number(gap[2]).toLocaleString('vi-VN',{maximumFractionDigits:3})
    return `Lợi ích thích ứng ${value} thấp hơn ngưỡng yêu cầu ${threshold}.`
  }
  return `Lý do chưa được ánh xạ: ${token}`
}

/** A full adaptive_gate.reasons entry may bundle several tokens separated by "; " (see unified_v22.py). Each is
 * translated independently so an unmapped token never hides the ones that did map. */
export function formatGateReason(reason:string):string {
  return reason.split(';').map(part => part.trim()).filter(Boolean).map(formatGateReasonToken).join(' ')
}

export const shortHash = (value:unknown) => typeof value === 'string' && value ? value.slice(0,12) : NO_DATA

export const errorTitle:Record<string,string> = {
  bad_goal_mode:'Goal mode không hợp lệ',bad_endpoints:'Entry và target phải khác nhau',
  frozen_config_violated:'Cấu hình V2.2 đã khóa bị thay đổi',timeout:'Quá thời gian giới hạn',
  worker_crashed:'Tiến trình bị dừng đột ngột',interrupted:'Phân tích bị gián đoạn',
}

export async function startUnifiedAnalysis(req:{datasetId:string;entry:string;target:string;goalMode:string;horizon:number},signal?:AbortSignal):Promise<UnifiedJob> {
  return apiJson('/api/analysis',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(req),signal}) as Promise<UnifiedJob>
}
export async function getUnifiedStatus(runId:string,signal?:AbortSignal):Promise<UnifiedJob> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}`,{signal}) as Promise<UnifiedJob>
}
export async function getUnifiedResult(runId:string,signal?:AbortSignal):Promise<UnifiedResult> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}/result`,{signal}) as Promise<UnifiedResult>
}
/** The one Demo-Mode action: stream the ZIP; the backend chooses entry/target/goal/horizon itself. */
export async function startAutoAnalysis(file:File):Promise<UnifiedJob> {
  return apiJson('/api/analysis/upload',{method:'POST',headers:{'Content-Type':'application/zip',
    'X-Upload-Filename':file.name},body:file}) as Promise<UnifiedJob>
}
/** Start the frozen auto workflow for a dataset that already exists in the registry. */
export async function startAutoAnalysisForDataset(datasetId:string,analysisDepth:AnalysisDepth='standard',task?:TaskPayload|null):Promise<UnifiedJob> {
  // The default body is exactly what it always was: depth and task fields are sent only when asked for.
  return apiJson('/api/analysis/auto',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({datasetId,...(analysisDepth==='deep'?{analysisDepth}:{}),...(task??{})})}) as Promise<UnifiedJob>
}

export interface DataQualityWarning {code:string;severity:'info'|'warning';count:number;categories:string[];impact:string;recommended_action:string}
/** Intake/build diagnostics. Counts and provenance only; absent on a backend that predates it. */
export interface DataQualityResponse {
  report:{status:'ready'|'ready_with_warnings'|'blocked_invalid_source'|string;warnings:DataQualityWarning[];blocked?:{code:string;message:string}
    readiness?:{entries?:{eligible:number;total?:number;with_outgoing_action?:number;by_assurance?:Record<string,number>}
      targets?:{eligible:number;by_scope?:Record<string,number>;selectable_without_identity_scope?:number};registered_scenarios?:number}
    booleans?:Record<string,{true:number;false:number;missing:number;invalid:number;invalid_types:Record<string,number>}>}
  summary?:{status?:string;warningCount?:number;warningCodes?:string[]}
  recordedParserVersion?:string|null;effectiveParserVersion?:string;parserVersionMismatch?:boolean}
export async function getDataQuality(datasetId:string,signal?:AbortSignal):Promise<DataQualityResponse> {
  return apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/data-quality`,{signal}) as Promise<DataQualityResponse>
}

export type TaskSelectionMode='auto'|'registered_scenario'|'user_selected_validated'
/** The modes a user can choose. `registered_scenario` stays in TaskSelectionMode only so historical runs can still be read. */
export type UserTaskMode='auto'|'user_selected_validated'
export type TaskPayload={taskSelectionMode:'user_selected_validated';entry:string;target:string;goalMode:string;horizon:number}
export interface EntryCandidate {id:string;name?:string;type:string|null;assurance:'explicit_low_privilege'|'no_known_privileged_signal'|'rejected_known_privileged'|'unknown'
  eligible:boolean;rejections:string[];warnings:string[];note?:string}
export interface TargetCandidate {id:string;name?:string;type:string|null;eligible:boolean;target_scope:string|null;security_class:string|null
  selectable:boolean;reason:string;provenance:Record<string,unknown>}
export interface CandidatePage<T> {items:T[];total:number;limit:number;offset:number;summary?:{nodes:number;eligible_count:number;source_highvalue_count:number}}
export interface TaskValidation {valid:boolean;rejections:string[];warnings:string[];
  prescreen:{status:'prescreen_path_found'|'prescreen_inconclusive'|'prescreen_unreachable'|'not_run'|string;enumeration_status?:string|null;limits?:Record<string,number>}
  /** `null` is unknown (not evaluated), never "no": validation only checks inputs. */
  claims:{inputs_valid:boolean;path_proven:boolean|null;choke_point_verified:boolean|null;adaptive_opportunity:boolean|null
    path_status?:'not_evaluated'|'prescreen_signal'|'verified';choke_point_status?:'not_evaluated'|string;adaptive_status?:'not_evaluated'|string}}
/** Read-only candidates for choosing a task; nothing is analysed to build the list. */
export async function getTaskCandidates<T>(datasetId:string,kind:'entries'|'targets',
  params:{q?:string;limit?:number;offset?:number;selectable?:boolean} = {},signal?:AbortSignal):Promise<CandidatePage<T>> {
  const query = new URLSearchParams({kind});
  if (params.q) query.set('q',params.q);if (params.limit) query.set('limit',String(params.limit))
  if (params.offset) query.set('offset',String(params.offset));if (params.selectable) query.set('selectable','true')
  return apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/task-candidates?${query}`,{signal}) as Promise<CandidatePage<T>>
}
export type RecommendationLevel='very_high'|'high'|'medium'|'unknown'|'not_recommended'
/** A structural hint, never a verdict: `exact_evaluated` is always false and every claim is `null` until an exact run concludes. */
export interface RecommendationItem {
  digest:string;entry:string;entry_name?:string;target:string;target_name?:string;goal_mode:string;horizon:number
  target_scope:string|null;target_security_class?:string|null;entry_assurance:string;level:RecommendationLevel
  priority_band:string;reasons:string[];structural_signals:string[];prescreen_status:string;lower_bound_distance?:number|null
  claims:{reachable:boolean|null;adaptive_gate_pass:boolean|null;choke_points:boolean|null;hard_choke_points:boolean|null}
  exact_evaluated:false}
export interface RecommendationPage {
  items:RecommendationItem[];total:number;limit:number;offset:number;next_offset:number|null
  level_counts:Record<RecommendationLevel,number>;level:RecommendationLevel|null;exact_evaluated:false
  universe:{pairs:number;prescreened:number}}
/** Read-only suggestions in small batches; nothing is analysed exactly to build them. */
export async function getTaskRecommendations(datasetId:string,params:{level?:RecommendationLevel|null;limit?:number;offset?:number} = {},
  signal?:AbortSignal):Promise<RecommendationPage> {
  const query = new URLSearchParams()
  if (params.level) query.set('level',params.level);if (params.limit) query.set('limit',String(params.limit))
  if (params.offset) query.set('offset',String(params.offset))
  return apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/task-recommendations${query.size?`?${query}`:''}`,{signal}) as Promise<RecommendationPage>
}
/** Validate an explicit task before any run exists. Returns the record even when the task is refused. */
export async function validateTask(datasetId:string,task:TaskPayload):Promise<TaskValidation> {
  return apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/task-validation`,{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(task)}) as Promise<TaskValidation>
}
/** Ask a running auto analysis to stop. Cooperative: the backend stops it between candidates, or kills it after a grace period. */
export async function cancelUnifiedRun(runId:string):Promise<UnifiedJob> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}/cancel`,{method:'POST'}) as Promise<UnifiedJob>
}
/** Explicit user action: continue a resumable run from its checkpoint (never automatic; the deadline is not renewed). */
export async function resumeUnifiedRun(runId:string):Promise<UnifiedJob> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}/resume`,{method:'POST'}) as Promise<UnifiedJob>
}
/** Permanently deletes a finished run and all of its artifacts on the server (not a hide). */
export async function deleteUnifiedRun(runId:string):Promise<{status:'deleted';runId:string}> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}/history`,{method:'DELETE'}) as Promise<{
    status:'deleted';runId:string
  }>
}
/** Re-run the same dataset as a new run; the parent run is never overwritten. */
export async function retryAutoAnalysis(runId:string):Promise<UnifiedJob> {
  return apiJson(`/api/analysis/${encodeURIComponent(runId)}/retry`,{method:'POST'}) as Promise<UnifiedJob>
}

export async function getUnifiedHistory(signal?:AbortSignal):Promise<UnifiedHistoryRow[]> {
  const value = await apiJson('/api/analysis/history',{signal}) as {contractVersion:string;runs:UnifiedHistoryRow[]}
  return Array.isArray(value?.runs) ? value.runs : []
}
