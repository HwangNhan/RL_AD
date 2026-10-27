/** Types, API client and safe formatters for the RL_ADPATH_V2_2_UNIFIED contract (/api/analysis/*).
 * Mirrors schemas/v22_unified_result.schema.json exactly; see docs/V22_UNIFIED_CONTRACT.md.
 * Every number/label shown comes from this backend result — the frontend never invents a metric. */
import {apiJson} from './research-report'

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
  selected?:Record<string,unknown>|null;selection_reasons?:string[]
  rejected_reason_counts?:Record<string,number>;search_budgets?:Record<string,number>
  effective_search_limits?:Record<string,number>;tie_break_digest?:string;selection_seconds?:number|null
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
  replay_evidence_present?:boolean|null;limitations?:string[]|null
}

export interface UnifiedResult {
  contract_version:'RL_ADPATH_V2_2_UNIFIED';run_id:string;analysis_level:AnalysisLevel
  ground_truth_status:GroundTruthStatus;comparison_status:ComparisonStatus
  dataset:UnifiedDataset;task_status?:TaskStatus;diagnostic_candidate?:DiagnosticCandidate|null;integrity:UnifiedIntegrity;graph_summary:GraphSummary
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

export interface UnifiedJob {
  runId:string;contractVersion:string;mode?:'auto'|'manual';datasetId:string|null
  entry?:string|null;target?:string|null;entryName?:string|null;targetName?:string|null
  status:'running'|'completed'|'failed'|'interrupted';progress?:StageProgress
  phase?:string;label?:string;fraction?:number
  sourceFilename?:string|null;sourceZipSha256?:string|null;datasetReused?:boolean|null;parentRunId?:string|null
  elapsedSeconds?:number|null;timeoutSeconds?:number;result?:UnifiedResult;error?:{code:string;message:string}
}
export interface UnifiedHistoryRow {
  runId:string;contractVersion:string;mode?:'auto'|'manual';datasetId:string|null
  entry?:string|null;target?:string|null;entryName?:string|null;targetName?:string|null
  status:string;finishedAt:string;analysisLevel:AnalysisLevel|null;comparisonStatus:ComparisonStatus|null
  sourceFilename?:string|null;sourceZipSha256?:string|null;datasetReused?:boolean|null;parentRunId?:string|null
  phase?:string;label?:string;fraction?:number;startedAt?:string|null;elapsedSeconds?:number|null
  taskStatus?:TaskStatus|null;chokePointCount?:number|null;diagnosticCandidate?:DiagnosticCandidate|null;qOverDp?:number|null;winTieLoss?:Record<string,WinTieLoss>|null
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
  evaluating_baselines:'Đánh giá BFS/Dijkstra/DP',replaying:'Replay và kiểm tra tính hợp lệ',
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
export const NO_TASK_MESSAGE = 'Chưa xác định được task phù hợp trong phạm vi đã khảo sát.'

export const analysisLevelLabel:Record<AnalysisLevel,string> = {
  adaptive_comparison:'So sánh thích ứng (có cơ hội chính sách thay đổi theo trạng thái)',
  path_and_choke_point:'Đường tấn công và choke point (không đủ cơ hội thích ứng)',
  unreachable:'Không thể tới mục tiêu',
  inconclusive:'Chưa thể kết luận',
}
export const methodObjectiveLabel:Record<string,string> = {
  minimize_hop_count:'BFS: tối thiểu số bước (hop)',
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

export async function startUnifiedAnalysis(req:{datasetId:string;entry:string;target:string;goalMode:string;horizon:number}):Promise<UnifiedJob> {
  return apiJson('/api/analysis',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(req)}) as Promise<UnifiedJob>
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
export async function startAutoAnalysisForDataset(datasetId:string):Promise<UnifiedJob> {
  return apiJson('/api/analysis/auto',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({datasetId})}) as Promise<UnifiedJob>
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
