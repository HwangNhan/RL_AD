/** Client for the versioned grounded-v2 endpoints (rl_final_integration_v1).
 * Exactly three methods exist in this contract: q_learning, dijkstra (traditional fewest-hop), greedy (topology-only).
 * Every number shown comes from the backend; the frontend never computes or invents a metric. */
import {ApiError,apiJson} from './research-report'
import type {ChokeEdge,ChokeMethodView,RemovalCheck,RequiredEdges} from './choke-semantics'

export const METHOD_KEYS = ['q_learning','dijkstra','greedy'] as const
export type MethodKey = typeof METHOD_KEYS[number]
export const METHOD_LABELS:Record<MethodKey,string> = {
  q_learning:'Q-learning — học từ trải nghiệm',
  dijkstra:'Dijkstra — đường ít bước nhất',
  greedy:'Greedy — bước gần mục tiêu nhất',
}
export const METHOD_SHORT:Record<MethodKey,string> = {q_learning:'Q-learning',dijkstra:'Dijkstra',greedy:'Greedy'}
/** Same categorical palette as the thesis figures (validated light-mode slots 1–3). */
export const METHOD_COLORS:Record<MethodKey,string> = {q_learning:'#2a78d6',dijkstra:'#eb6834',greedy:'#1baf7a'}
export const GOAL_MODES = ['DOMAIN_ADMIN_PRIVILEGE','OBJECT_CONTROL','MEMBERSHIP_REACHED','REPLICATION_REACHED','TGS_ACQUIRED','PRIVILEGE_REACHED','TICKET_OBTAINED'] as const
export type GoalMode = typeof GOAL_MODES[number]

export interface RouteStep {actionId:string;type:string;source:string;target:string;sourceName:string;targetName:string;edgeKey:string;padding?:boolean}
export interface MethodResult {
  key:MethodKey;variant:string;label:string;description:string;reads:string[]
  expected_return:number;p_goal:number;p_detected:number;expected_actions:number
  cold_latency_s:number;warm_latency_s:number;serving_ram_bytes:number;training_seconds:number|null
  route:{steps:RouteStep[];reaches_goal:boolean}
  seed?:number;episodes?:number;stored_path_bytes?:number
  cache?:{key:string;status:'miss'|'hit'|'corrupt'|'corrupt_retrained';corrupt_reason:string|null;training_seconds?:number;states?:number}
}
export interface ComparisonRow {
  metric:string;label:string;direction:'higher'|'lower';values:Partial<Record<MethodKey,number>>;best:MethodKey[]
  q_vs:Partial<Record<'dijkstra'|'greedy',{favour_q:number;outcome:'q_better'|'q_worse'|'tie'}>>
}
export type ChokeMethod = ChokeMethodView & {top3:(RouteStep & ChokeEdge)[];padded:number}
export interface GroundedResult {
  contract_version:string
  methods:Record<MethodKey,MethodResult>
  comparison:{scope:string;rows:ComparisonRow[];strengths:string[];limitations:string[]}
  choke_points:{k:number;scope:string;note:string;paddingNote?:string;status:'complete'|'inconclusive';reason?:string;methods:Record<MethodKey,ChokeMethod>;semantics_version?:string;occupancy_unit?:string;occupancy_horizon?:number;required_edges?:RequiredEdges[];removal_checks?:RemovalCheck[]}
  metadata:{
    analysisId?:string;datasetId:string;datasetName?:string;datasetSha256:string;seed:number;seedSource:string
    task:{entry:string;target:string;goal_mode:string;entryName:string;targetName:string;dStar:number;horizon:number}
    manifest:{seed:number;sha256:string;edgeCount:number;distribution:string}
    config:{sha256:string;episodes:number}
    graph:{nodes:number;edges:number;actions:number;sliceActions:number}
    thesisEvidence:false;holdoutIncluded:false;researchSupplementary:unknown
    engine?:string;semanticsVersion?:string;finishedAt?:string;goalMeaning?:string
    finalStateMeaning?:{controls_target_object:boolean;controlled_member_of_target:boolean;domain_admin_accounts?:string[]|null}|null
  }
}
export const GOAL_MODE_MEANING:Record<GoalMode,string> = {
  DOMAIN_ADMIN_PRIVILEGE:'Kiểm soát một tài khoản có quyền Domain Admin trong mô hình: tác tử kiểm soát một tài khoản (User hoặc Computer) là thành viên trực tiếp, lồng nhau hoặc vừa được thêm của nhóm Domain Admins đích (so theo SID). Điều khiển đối tượng nhóm không tính; điều khiển Domain Controller không bắt buộc.',
  OBJECT_CONTROL:'Điều khiển chính đối tượng đích. Với nhóm Domain Admins: điều khiển đối tượng nhóm, chưa có nghĩa là một tài khoản đã thành thành viên, và chưa có nghĩa là điều khiển Domain Controller.',
  PRIVILEGE_REACHED:'Đích nằm trong quyền hiệu lực: điều khiển đích, hoặc một principal đang điều khiển là thành viên của đích.',
  MEMBERSHIP_REACHED:'Principal xuất phát trở thành thành viên trực tiếp của nhóm đích.',
  REPLICATION_REACHED:'Điều khiển đích và đích có hành động sao chép thư mục. Chỉ áp dụng cho đích Domain.',
  TGS_ACQUIRED:'Lấy được vé dịch vụ của đích (Kerberoast). Không tự cấp quyền điều khiển đích.',
  TICKET_OBTAINED:'Lấy được vé của đích. Không tự cấp quyền điều khiển đích.',
}
/** Short labels of the goal selector. Goal A follows the registered proposal; B is kept for the earlier results. */
export const GOAL_MODE_LABEL:Record<GoalMode,string> = {
  DOMAIN_ADMIN_PRIVILEGE:'Kiểm soát một tài khoản có quyền Domain Admin trong mô hình (goal A, đề cương)',OBJECT_CONTROL:'Điều khiển đối tượng nhóm (goal B, chế độ lịch sử · historical/object-control comparison)',
  MEMBERSHIP_REACHED:'Start thành thành viên trực tiếp',REPLICATION_REACHED:'Sao chép thư mục (đích Domain)',TGS_ACQUIRED:'Lấy vé dịch vụ',
  PRIVILEGE_REACHED:'Đích nằm trong quyền hiệu lực',TICKET_OBTAINED:'Lấy vé',
}
/** Goal A applies to a Domain Admins group: a Group whose SID ends in -512. */
export const isDomainAdminsSid = (sid:string) => /-512$/.test(sid)

export interface AnalysisRow {
  analysisId:string;status:'queued'|'running'|'completed'|'failed'|'cancelled'|'timed_out'|'interrupted';datasetId?:string;datasetName?:string
  entry?:string;target?:string;entryName?:string;targetName?:string;goalMode?:string;startedAt?:string
  progress?:{phase:string;fraction:number;stage?:string|null};elapsedSeconds?:number;error?:{code:string;message:string}
  result?:GroundedResult;returns?:Partial<Record<MethodKey,number|null>>;cache?:string;chokeStatus?:string
}
export interface EndpointNode {id:string;name:string;type?:string|null}
export interface Endpoints {datasetId:string;total:number;nodes:EndpointNode[];suggestions:{sourceId:string;sourceName:string;targetId:string;targetName:string;goalMode?:string}[]}

export async function uploadZip(file:File):Promise<string> {
  try {
    const admitted = await apiJson('/api/analysis/grounded-v2/upload',{method:'POST',
      headers:{'Content-Type':'application/zip','X-Upload-Filename':encodeURIComponent(file.name)},body:file}) as {id:string}
    return admitted.id
  } catch (error) {
    // A ZIP that is already registered keeps its existing dataset (no overwrite); reuse it.
    if (error instanceof ApiError && error.status === 409) {
      const match = /"datasetId"\s*:\s*"([^"]+)"/.exec(error.message)
      if (match) return match[1]
    }
    throw error
  }
}
/** Readable message of a failed call: the contract's {"detail":{"code","message"}} when present, never a raw exception dump. */
export function errorText(error:unknown):string {
  const text = error instanceof Error ? error.message : String(error)
  const body = text.indexOf('{')
  if (body >= 0) {
    try {
      const detail = (JSON.parse(text.slice(body)) as {detail?:{code?:string;message?:string}|string}).detail
      if (detail && typeof detail === 'object' && detail.message) return `${detail.message}${detail.code ? ` (mã lỗi: ${detail.code})` : ''}`
      if (typeof detail === 'string') return detail
    } catch { /* not a JSON body: fall through */ }
  }
  return error instanceof TypeError ? 'Không kết nối được backend.' : text
}
export const getEndpoints = (datasetId:string,q='') =>
  apiJson(`/api/analysis/grounded-v2/datasets/${encodeURIComponent(datasetId)}/endpoints?q=${encodeURIComponent(q)}`) as Promise<Endpoints>
export const startAnalysis = (body:{datasetId:string;entry:string;target:string;goalMode:GoalMode;seed?:number}) =>
  apiJson('/api/analysis/grounded-v2',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}) as Promise<AnalysisRow>
export const getAnalysis = (id:string) => apiJson(`/api/analysis/grounded-v2/${encodeURIComponent(id)}`) as Promise<AnalysisRow>
export const getHistory = () => apiJson('/api/analysis/grounded-v2/history') as Promise<{analyses:AnalysisRow[]}>
export const exportUrl = (id:string,format:'json'|'csv'|'md') => `/api/analysis/grounded-v2/${encodeURIComponent(id)}/export?format=${format}`

export interface EvidenceComparison {
  metric:string;label:string;direction:'higher'|'lower';unit:string;values:Record<MethodKey,number|null>
  vs:Record<'dijkstra'|'greedy',{outcome:'q_wins'|'q_loses'|'not_confirmed'|'not_applicable';diffFavourQ?:number;ci95?:[number,number];groupsWTL?:[number,number,number]}>
}
export interface EvidenceFinding {metric:string;opponent:string;ci95:string;groups_w_t_l:string}
export interface FinalResults {
  methods:Record<MethodKey,{key:MethodKey;label:string;values:Record<string,number|null>}>
  comparison:EvidenceComparison[]
  choke_points:{scope:string;k:number;rows:EvidenceComparison[];note:string}
  metadata:{freezeDate:string;finalMethod:string;holdout:{entries:number;manifests:number[];q_seeds:number[];groups:number;q_runs:number}
    strengths:EvidenceFinding[];limitations:EvidenceFinding[]
    winRule:string;amendment:{name:string;made_after_holdout:boolean;reason:string};qRetrained:boolean
    strongComparatorNote:string;forbiddenClaims:string[];figures:string[];verifiedFiles:Record<string,string>}
}
export const getFinalResults = () => apiJson('/api/research/rl-final-results') as Promise<FinalResults>

/** vi-VN number with a fixed number of decimals; null/undefined -> "—". */
export function vn(value:number|null|undefined,digits=3):string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toLocaleString('vi-VN',{minimumFractionDigits:digits,maximumFractionDigits:digits})
}
export function seconds(value:number|null|undefined):string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  if (value === 0) return '0 s'
  if (value < 1e-3) return `${vn(value*1e6,2)} µs`
  if (value < 1) return `${vn(value*1e3,1)} ms`
  return `${vn(value,1)} s`
}
export function bytes(value:number|null|undefined):string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  if (value < 1024) return `${vn(value,0)} B`
  if (value < 1048576) return `${vn(value/1024,1)} KiB`
  return `${vn(value/1048576,2)} MiB`
}
export function metricValue(metric:string,value:number|null|undefined):string {
  if (metric.endsWith('_s') || metric === 'training_seconds') return seconds(value)
  if (metric.includes('ram') || metric.includes('bytes')) return bytes(value)
  if (metric === 'expected_return' || metric === 'expected_actions' || metric === 'choke_delta_V') return vn(value,2)
  return vn(value,3)
}
export const OUTCOME_TEXT = {q_wins:'✓ Q thắng',q_loses:'✗ Q thua',not_confirmed:'? Chưa xác nhận',not_applicable:'– Không áp dụng'} as const
export const TASK_OUTCOME_TEXT = {q_better:'Q tốt hơn',q_worse:'Q kém hơn',tie:'Hòa'} as const

export async function cancelAnalysis(analysisId:string):Promise<AnalysisRow> {
  return apiJson(`/api/analysis/grounded-v2/${encodeURIComponent(analysisId)}/cancel`,{method:'POST'}) as Promise<AnalysisRow>
}
